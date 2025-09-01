#!/usr/bin/env python3
import sys
import os
import email
import mimetypes
import tempfile
import subprocess
import time
import pigpio
from email import policy
from email.parser import BytesParser
from weasyprint import HTML, CSS
import html

# Processing files -------------------------------------------------------------

WORKDIR = "/home/pi"
# PDF created by weasyprint
PDF_FILE = os.path.join(WORKDIR, "email_print.pdf")
# TIFF created by ghostscript
TMP_TIFF = os.path.join(WORKDIR, "tmp_fax.tiff")
# TIFF post-processed by tiffcp
FAX_TIFF = os.path.join(WORKDIR, "send_fax.tif")


# Fax + SLIC settings ----------------------------------------------------------

PWM_PIN = 18  # dialtone pin
SHK_PIN = 17  # switch hook
RM_PIN = 27   # ringing mode
FR_PIN = 22   # forward/reverse

dialtone_freq = 425
dialtone_duty = 10000  # 1% duty
ringtone_freq = 25
cadence_ring_on = 1
cadence_ring_off = 3
max_rings = 20

FAX_NUMBER = "1234"
MODEM_DEVICE = "/dev/ttyACM0"


# Setup pigpio -----------------------------------------------------------------

pi = pigpio.pi()
if not pi.connected:
    print("[ERROR] Failed to connect to pigpio daemon!", file=sys.stderr)
    sys.exit(1)

pi.set_mode(SHK_PIN, pigpio.INPUT) # currently unused
pi.set_mode(FR_PIN, pigpio.OUTPUT)
pi.set_mode(RM_PIN, pigpio.OUTPUT)
pi.write(FR_PIN, 1)


# Ringing functions ------------------------------------------------------------

def ring_on(duration):
    pi.write(RM_PIN, 1)
    toggle_interval = 1 / (ringtone_freq * 2)
    end_time = time.time() + duration
    state = 0
    while time.time() < end_time:
        pi.write(FR_PIN, state)
        time.sleep(toggle_interval)
        state = 1 - state
    pi.write(FR_PIN, 1)

def ring_off(duration):
    pi.write(RM_PIN, 0)
    pi.write(FR_PIN, 1)
    time.sleep(duration)


# Email to PDF -----------------------------------------------------------------

def email_to_pdf():
    raw = sys.stdin.buffer.read()
    msg = BytesParser(policy=policy.default).parsebytes(raw)

    date = msg.get("date", "").strip()
    subject = msg.get("subject", "").strip()
    sender = msg.get("from", "").strip()

    body_text = ""
    images = []

    if msg.is_multipart():
        for part in msg.walk():
            ctype = part.get_content_type()
            disp = str(part.get("Content-Disposition", "")).lower()
            if ctype == "text/plain" and "attachment" not in disp:
                body_text = part.get_content()
            elif ctype.startswith("image/"):
                ext = mimetypes.guess_extension(ctype) or ".bin"
                with tempfile.NamedTemporaryFile(delete=False, suffix=ext) as tmp:
                    tmp.write(part.get_payload(decode=True))
                    images.append(tmp.name)
    else:
        body_text = msg.get_content()

    body_text = html.escape(body_text)

    html_content = f"""
<html>
<head>
  <meta charset="utf-8">
  <style>
    body {{
      font-family: monospace;
      font-size: 9pt;
      font-weight: 600;
      line-height: 1.5;
      margin: 0 20pt 0;
      white-space: pre-wrap;
    }}
    .meta {{ margin: 0; padding: 0; }}
    .body-text {{ margin: 0; padding: 0; }}
    .attachment {{ page-break-inside: avoid; margin: 0; padding: 0; }}
    img {{ max-width: 100%; height: auto; display: block; margin: 0; }}
    hr {{ border: none; border-bottom: 1px dotted #000; }}
  </style>
</head>
<body>
<div class="meta">
Date: {html.escape(date)}
From: {html.escape(sender)}
Subject: {html.escape(subject)}
</div>
<hr/>
<div class="body-text">
{body_text}
</div>
    """

    for img_path in images:
        html_content += f"""
<div class="attachment">
<img src="file://{img_path}">
</div>
        """

    html_content += "</body></html>"

    # Pre-render to compute layout
    doc = HTML(string=html_content).render(
        stylesheets=[CSS(string="@page { size: 210mm 1000mm; margin: 0mm; }")]
    )

    # Get the actual content height
    content_height = doc.pages[0]._page_box.children[0].children[0].height

    # Re-render the page with the correct size
    doc = HTML(string=html_content).render(
        stylesheets=[CSS(string=f"@page {{ size: 210mm {content_height}px; margin: 0mm; }}")]
    )
    doc.write_pdf(PDF_FILE)

    for img_path in images:
        os.unlink(img_path)

    print(f"[INFO] Saved PDF to {PDF_FILE}", file=sys.stderr)
    return PDF_FILE


# Main flow --------------------------------------------------------------------

def main():
    try:
        # Create the PDF
        print("creating PDF from email...")
        pdf_path = email_to_pdf()

        # Convert PDF to 1-bit TIFF
        print("converting PDF to fax TIFF...")
        subprocess.run(
            f"gs -q -dNOPAUSE -dBATCH -sDEVICE=tiffg3 -r204x96 -sOutputFile={TMP_TIFF} {PDF_FILE}",
            shell=True, check=True
        )

        # Enforce strict fax Group 3 encoding in TIFF
        subprocess.run(
            f"tiffcp -c g3 {TMP_TIFF} {FAX_TIFF}",
            shell=True, check=True
        )

        # Ring the fax machine
        print("start ringing...")
        rings = max_rings
        while True:
            ring_on(cadence_ring_on)
            ring_off(cadence_ring_off)
            rings -= 1
            if pi.read(SHK_PIN) == 1:  # off hook
                break
            if rings <= 0:
                print("[WARN] no answer", file=sys.stderr)
                return

        # Play dialtone
        print("hook off, playing dialtone...")
        pi.hardware_PWM(PWM_PIN, dialtone_freq, dialtone_duty)

        # Launch sendfax
        fax_cmd = f"sudo stdbuf -o0 sendfax -vvv -l {MODEM_DEVICE} -n -R 1 {FAX_NUMBER} {FAX_TIFF} 2>&1 | tee faxlog.txt"
        print("launching fax process...")
        process = subprocess.Popen(fax_cmd, shell=True)

        # Give modem time to dial
        time.sleep(3)

        # Stop dialtone
        print("stopping dialtone...")
        pi.hardware_PWM(PWM_PIN, 0, 0)

        process.wait()
        print(f"sendfax exited with code {process.returncode}", file=sys.stderr)

    except KeyboardInterrupt:
        pass
    finally:
        pi.hardware_PWM(PWM_PIN, 0, 0)
        pi.write(RM_PIN, 0)
        pi.write(FR_PIN, 0)
        pi.stop()

        # Clean up processing files
        for f in (TMP_TIFF, FAX_TIFF):
            try:
                if os.path.exists(f):
                    os.remove(f)
                    print(f"Deleted {f}")
            except Exception as e:
                print(f"Warning: could not delete {f}: {e}")

if __name__ == "__main__":
    main()
