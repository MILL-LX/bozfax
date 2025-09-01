#!/usr/bin/env python3
import sys
import os
import email
import base64
import mimetypes
import tempfile
from email import policy
from email.parser import BytesParser
from weasyprint import HTML, CSS

def main():
    # Read raw email from stdin
    raw = sys.stdin.buffer.read()
    msg = BytesParser(policy=policy.default).parsebytes(raw)

    # Extract headers
    date = msg.get("date", "").strip()
    subject = msg.get("subject", "").strip()
    sender = msg.get("from", "").strip()

    # Collect body text (prefer plain text over HTML)
    body_text = ""
    images = []

    if msg.is_multipart():
        for part in msg.walk():
            ctype = part.get_content_type()
            disp = str(part.get("Content-Disposition", "")).lower()

            if ctype == "text/plain" and "attachment" not in disp:
                body_text = part.get_content()
            elif ctype.startswith("image/"):
                # Save image to temp dir, return file:// path
                ext = mimetypes.guess_extension(ctype) or ".bin"
                with tempfile.NamedTemporaryFile(delete=False, suffix=ext) as tmp:
                    tmp.write(part.get_payload(decode=True))
                    images.append(tmp.name)
    else:
        # Not multipart, just text
        body_text = msg.get_content()

    # Escape HTML special chars
    import html
    body_text = html.escape(body_text)

    # Build simple HTML layout for WeasyPrint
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
      padding: 0;
      white-space: pre-wrap; /* preserve newlines */
    }}
    .meta {{
      padding: 0;
      margin: 0;
    }}
    .body-text {{
      padding: 0;
      margin: 0;
    }}
    .attachment {{
      margin: 0;
      padding: 0;
      page-break-inside: avoid;
    }}
    img {{
      max-width: 100%;
      height: auto;
      display: block;
      margin: 0;
    }}
    hr {{
        border: 1px dotted #000;
        border-style: none none dotted;
    }}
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

    # Append image attachments
    for img_path in images:
        # print(img_path)
        html_content += f"""
<div class="attachment">
<img src="file://{img_path}">
</div>
        """

    html_content += "</body></html>"

    # First render to compute layout
    doc = HTML(string=html_content).render(
        stylesheets=[CSS(string="""
            @page { size: 210mm 1000mm; margin: 0mm; }
        """)])

    # Get the actual content height
    content_height = doc.pages[0]._page_box.children[0].children[0].height

    # Re-render the page with the correct size
    output_pdf = "/home/pi/email_flat.pdf"
    doc = HTML(string=html_content).render(
        stylesheets=[CSS(string=f"""
            @page {{ size: 210mm {content_height}px; margin: 0mm; }}
        """)])
    doc.write_pdf(output_pdf)

    print(f"Saved PDF to {output_pdf}", file=sys.stderr)

    # Cleanup temp image files
    for img_path in images:
        os.unlink(img_path)

if __name__ == "__main__":
    main()
