# Charging a laptop and phone without mains power

This laptop may be your way into the library. Protect its battery first, then find power.

## Do this first

1. **Save the battery.** Dim the screen, turn off Wi-Fi and Bluetooth, close other programs. Shut the laptop down when you are not reading.
2. **Write the most important steps on paper** while the screen still works. Print the emergency pages before a crisis.
3. **Read the label on the laptop's charger.** You need the output: volts (V), amps (A) and watts (W). If there are no watts: volts x amps = watts.
4. **Does it charge through USB-C?** Then most of the ways below are easy. If not, you need a car adapter made for your laptop model.
5. **Charge a phone first if you need it to call for help.** It needs far less power.

## Easiest ways, best first

1. **Power bank with USB-C "PD" (Power Delivery).** Its watts should match the laptop charger, often 45 to 100 W. A 20,000 mAh bank holds about 74 Wh. That is roughly one laptop charge.
2. **Car, with a USB-C PD car charger or the right laptop car adapter.** The car stands **outdoors, never in a garage**, even with the door open. [1: p. 2] Do not empty the car battery, or the car will not start.
3. **Folding solar panel with USB-C PD.** Choose one with about double the watts the laptop needs. A light cloud changes little. A heavy cloud can almost stop it. Charge in the day, use the laptop at night. (Low-tech Magazine) Expect little in a dark winter.
4. **Portable power station** (a big battery with sockets). Fill it from the wall now, and from a solar panel later.
5. **Petrol generator with an inverter.** Outdoors only, at least 6 m (20 feet) from windows, doors and garages. [2: p. 1] Charge everything at once, then switch it off.

## Build it: small 12 V solar system

A good first project. 12 V does not normally give a dangerous shock, but a short circuit can cause fire or make a battery explode. Read the whole guide first: search the Archives for "How to Build a Small Solar Power System".

**Parts:** 12 V solar panel, 12 V solar charge controller, sealed 12 V lead-acid battery, fuses, thick cable, and a 12 V USB-C PD car charger.

1. Put a fuse in the positive wire, as close to the battery as possible.
2. Cover the panel or work after sunset.
3. Connect the **battery** to the charge controller.
4. Connect the **solar panel** to the charge controller.
5. Connect the **USB-C car charger** to the load output of the controller. Check that the controller allows enough amps.
6. To take it apart, go backwards: load, panel, battery.

**Never** connect a panel straight to a battery. **Never** connect the panel to the controller before the battery.

## Build it: bicycle generator

Hard work for little power: about 50 to 100 W while you pedal, and roughly half or more is lost before it reaches the laptop. Good for phones, lights and a radio. Full guide: search the Archives for "Bicycle generator: The ultimate DIY guide".

**Parts:** bicycle on a firm stand, belt and pulley, permanent-magnet DC motor used as generator, diode (25 A, at least 35 V), fuse (25 A), charge regulator, 12 V lead-acid battery, and a 12 V USB-C PD car charger.

1. Lift the back wheel and fix the bicycle so it cannot tip.
2. Run a belt from the wheel to the pulley on the motor. Keep fingers, hair and clothes away. Fit a cover.
3. The positive wire goes from the motor through the diode, the regulator and the fuse to the battery. The diode stops the battery from driving the motor.
4. The negative wire goes from the motor through the regulator to the battery.
5. Plug the USB-C charger into the battery side, with its own fuse. **Never connect the laptop straight to the motor.** The voltage jumps and can destroy it.
6. Let someone who knows electronics check it before the first use.

Do not use a car alternator. It must spin too fast for pedalling. (Appropedia)

## Other generators

- **Small wind or water turbine:** possible, but not a beginner's project. Search the Archives for "micro hydro" or "wind turbine".
- **Anything with 230 V:** buy it ready-made. Do not build it. It can kill.
- **A well pump:** a bicycle is far too weak. See `own-well.md`.

## Do not

- Do not mix up plus and minus. Do not let the two wires touch.
- Do not charge a battery in a closed room or box. It can give off explosive gas. [3: p. 38] Keep flames and sparks away, also for hours after charging. [3: p. 40, 41]
- Do not leave out the fuse. A short circuit can cause fire, burns and explosions. [3: p. 37]
- Do not open or build lithium batteries. Do not use a swollen or hot one.
- Do not use an adapter with the wrong volts or the wrong plug.
- Do not run an engine or generator indoors. See `carbon-monoxide-and-heating.md`.
- Do not plug anything you built into a wall socket.

## Prepare now

- Test your laptop with the power bank or car charger **before** you need it.
- **A home server also stops in a blackout.** Keep a copy of the library on a USB disk that works with this laptop.
- Buy spare fuses, a cheap multimeter, and a small battery or wind-up radio.

## Source files

`[1: p. 5]` means source 1, PDF page 5. The solar steps come from Low-tech Magazine (2023) and the bicycle steps from Appropedia, both in the Archives. The regulator and USB-C parts, the watts for laptops and power banks, and the advice on what to buy are general advice, not from a book in this library.

1. `2-survival/power/outage/cpsc-464-carbon-monoxide.pdf`
2. `2-survival/power/outage/ready-gov-power-outages.html`
3. `2-survival/power/solar-and-batteries/fsec-batteries-charge-control-pv.pdf`
