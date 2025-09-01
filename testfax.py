import pigpio
import subprocess
import time
import shlex
import sys

# set up pigpio
pi = pigpio.pi()
if not pi.connected:
    print("Failed to connect to pigpio daemon!")
    exit()

# pin definitions
PWM_PIN = 18 # for dialtone, connected to SLIC VIN
SHK_PIN = 17 # switch hook, is high when line is off hook
RM_PIN = 27  # ringing mode, put high to put line in ringing state
FR_PIN = 22  # forward/reverse, toggle to produce ringing output

# dial and ring tones config
dialtone_freq = 425
dialtone_duty = 10000  # 1% duty cycle (volume)
ringtone_freq = 25
cadence_ring_on = 1
cadence_ring_off = 3
max_rings = 20

# fax config
fax_number = "1234"
fax_file = "test_fax.tif"
modem_device = "/dev/ttyACM0"
# fax_command = f"sudo stdbuf -o0 sendfax -v -l {modem_device} -n -R 1 {fax_number} {fax_file}"
fax_command = f"sudo stdbuf -o0 sendfax -vvv -l {modem_device} -n -R 1 {fax_number} {fax_file} 2>&1 | tee faxlog.txt"

# setup SLIC pins
pi.set_mode(SHK_PIN, pigpio.INPUT) # currently unused
pi.set_mode(FR_PIN, pigpio.OUTPUT)
pi.set_mode(RM_PIN, pigpio.OUTPUT)
pi.write(FR_PIN, 1)

def ring_on(duration):
    pi.write(RM_PIN, 1)
    toggle_interval = 1/(ringtone_freq*2)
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

try:

    # wait for the fax to heat up
    #time.sleep(60)

    # ring the line
    print("start ringing...")
    rings = max_rings
    while True:
        print(rings)
        ring_on(cadence_ring_on)
        ring_off(cadence_ring_off)
        rings -= 1
        if pi.read(SHK_PIN) == 1:
            break
        if rings <= 0:
            print("no answer")
            sys.exit

    # once the machine picks up the call, start the dialtone
    print("hook off...")
    print("playing dialtone...")
    pi.hardware_PWM(PWM_PIN, dialtone_freq, dialtone_duty)

    # start fax process and monitor output
    print("launching fax process...")
    process = subprocess.Popen(
        fax_command,
        shell=True
    )

    # wait a few seconds for the modem to dial
    time.sleep(3)

    # stop the dialtone
    print("stopping dialtone...")
    pi.hardware_PWM(PWM_PIN, 0, 0)

    time.sleep(3)

    process.wait()
    print(f"sendfax exited with code: {process.returncode}")

except KeyboardInterrupt:
    pi.hardware_PWM(PWM_PIN, 0, 0)
    pi.write(RM_PIN, 0)
    pi.write(FR_PIN, 0)
    pi.stop()

finally:
    pi.hardware_PWM(PWM_PIN, 0, 0)
    pi.write(RM_PIN, 0)
    pi.write(FR_PIN, 0)
    pi.stop()