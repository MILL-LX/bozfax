![](images/logo_bozfax.jpg)

# Email to Fax Gateway

An internet connected vintage fax machine, that receives emails and prints them as a fax.

Using a Raspberry Pi and a Canon FAX-T20.  A SLIC module is used to create a local phone line between the fax machine and a usb fax modem attached to the Pi.

![](images/bozfax.jpg)

Gateway pipeline:
1. Getmail - fetch the email
2. WeasyPrint - create a PDF with email contents and image attachments
3. Ghostscript and LibTIFF - convert the PDF into a fax ready TIFF
4. Mgetty+Sendfax - fax the tiff to the fax machine via the usb modem, using pigpio to interface with the SLIC module

_Thanks to [The Phone Friend](https://hackaday.io/project/190181-the-phone-friend) project by Steph for some info on how to use the SLIC module._


![](images/test_faxes.jpg)

## BOM

- Raspberry Pi Zero 2 W
- StarTech USB56KEMH2 56K V.92 USB Fax Modem
- Silvertel AG1171 SLIC module
- 5V DC-DC converter
- 4 channel logic level converter module
- 10nF ceramic capacitor, some LEDs and resistors

[Enclosure CAD model on Onshape](https://cad.onshape.com/documents/8b0aac59bdc7e419613a8853/w/6f2e542fcd0e77915f216894/e/2b8b285832c419a5132cec0f?renderMode=0&uiState=68b5eb0cb8ee11ef9ca8424e)  

![](images/wiring_diagram.png)

![](images/bozfax_gateway.jpg)


## Installation

Tested with Raspberry Pi Os Legacy (Bullseye) 32Bit Lite

### Setup PDF to fax pipeline

Install required packages and some useful tools:  
`sudo apt install minicom mgetty mgetty-fax pigpio python3-pigpio enscript ghostscript imagemagick libtiff-tools`

Configure mgetty:  
`/etc/mgetty/mgetty.config`
```
fax-id "BOZFAX"
speed 38400
data-only no
modem-type class1
rings 1

port ttyUSB0
   fax y
   toggledtr yes
   modem-init-string AT&F0S7=60X3
```
```
sudo mkdir -p /var/spool/fax/outgoing
sudo chown -R uucp:uucp /var/spool/fax
sudo chmod -R 755 /var/spool/fax
```

Enable pigpiod deamon:
```
sudo systemctl enable pigpiod
```

### Setup Email to PDF pipeline

Install getmail:  
`sudo apt install getmail6`

Install weasyprint dependencies:  
`sudo apt install python3-pip python3-cffi libcairo2 libpango-1.0-0 libpangocairo-1.0-0 libgdk-pixbuf2.0-0 libffi-dev shared-mime-info python3-pil python3-fonttools python3-pyphen`

Install remaining weasyprint dependencies with pip:  
`pip3 install cssselect2 pydyf tinyhtml5`

Install weasyprint without upgrading pillow, which wouldn't compile on the raspberry:  
`pip3 install --no-binary :all: --no-deps weasyprint`

Configure getmail:  
`/home/pi/.getmail/getmailrc`
```
[retriever]
type = <SimplePOP3SSLRetriever or SimpleIMAPSSLRetriever>
server = <mail server eg: pop.gmail.com>
port = <port eg: 995>
username = <user>
password = <pass>
mailboxes = ("INBOX/<folder name>",) # optional

[destination]
type = MDA_external
path = /home/pi/bozfax.py
arguments = ()

[options]
verbose = 1
delete = false
```

Put `bozfax.py` in home dir and make executable:  
`chmod +x /home/pi/bozfax.py`

Test whole pipeline:  
`getmail --rcfile getmailrc --verbose`

Edit crontab and add job, here it runs every 10mins:  
`crontab -e`  
`*/10 * * * * /usr/bin/getmail --rcfile ~/.getmail/getmailrc --quiet`

## Testing

### Test PDF creation

make the script executable:  
`chmod +x testpdf.py`

test converting a saved email:  
`python3 testpdf.py < test_email.eml`

### PDF to fax ready TIFF

1. Convert PDF to 1-bit TIFF:  
`gs -q -dNOPAUSE -dBATCH -sDEVICE=tiffg3 -r204x96 -sOutputFile=tmp_fax.tiff test_fax.pdf`

2. Enforce strict fax Group 3 encoding:  
`tiffcp -c g3 tmp_fax.tiff test_fax.tif`

### Test fax sending

make the script executable:  
`chmod +x testfax.py`

Test sending `test_fax.tif`:  
`python3 testfax.py`
