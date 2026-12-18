# Why won't your phone read ski gloves?

**1.** Inside this glass, your finger is leaking electricity.
- A human finger can close an electrical circuit because the human body conducts electricity.
  - mit.edu: "Human beings are good conductors, explains Neil Gershenfeld, director of MIT's Center for Bits and Atoms, so using our fingers to close an electrical circuit makes it very easy to detect human touch with high fidelity." (https://engineering.mit.edu/ask-an-engineer/how-do-touch-sensitive-screens-work)
  - things-embedded.com: "Capacitive screens respond to the electrical conductivity of skin, not its temperature." (https://things-embedded.com/us/faq/how-do-touch-screens-work)

**2.** Under that glass sits a grid of hair-thin clear wires, crossing again and again.
- Capacitive screens use a grid of tiny transparent electrodes placed under the glass surface.
  - mit.edu: "The surface of a touchscreen is blanketed with a grid of electrodes." (https://engineering.mit.edu/ask-an-engineer/how-do-touch-sensitive-screens-work)
  - whitescreen.work: "A grid of tiny electrodes under the glass is scanned repeatedly." (https://whitescreen.work/touch-interactive/how-touchscreens-work/)

**3.** The top sheet's clear, so the picture still reaches you.
- A touchscreen typically has multiple layers, including a glass or plastic panel with a transparent conductive layer on top.
  - hp.com: "A touchscreen typically consists of multiple layers, including a glass or plastic panel with a transparent conductive layer on top." (https://www.hp.com/us-en/tech-takes/monitors/explainer/how-do-touch-screens-work.html)
  - things-embedded.com: "A touch screen is a display with a transparent sensor in front of it, or around its edges, that detects where it is touched." (https://things-embedded.com/us/faq/how-do-touch-screens-work)

**4.** Zoom in where wires cross. A tiny charge waits there for your skin.
- Capacitive screens use a grid of tiny transparent electrodes placed under the glass surface.
  - mit.edu: "The surface of a touchscreen is blanketed with a grid of electrodes." (https://engineering.mit.edu/ask-an-engineer/how-do-touch-sensitive-screens-work)
  - whitescreen.work: "A grid of tiny electrodes under the glass is scanned repeatedly." (https://whitescreen.work/touch-interactive/how-touchscreens-work/)
- When a finger touches a capacitive screen, it changes the stored electrical charge at nearby electrode crossing points.
  - whitescreen.work: "When a finger comes near, the stored charge at nearby crossing points changes, and the controller calculates the touch position from those changes." (https://whitescreen.work/touch-interactive/how-touchscreens-work/)
  - ieee.org: "when a conductive object such as a bare finger approaches the surface, it disturbs the electrostatic field at the grid intersection, and the controller triangulates the contact position from the magnitude of capacitance changes across multiple electrodes." (https://technav.ieee.org/topic/touch-sensitive-screens/)

**5.** Press there, and the stored charge shifts. A chip reads that shift.
- When a finger touches a capacitive screen, it changes the stored electrical charge at nearby electrode crossing points.
  - whitescreen.work: "When a finger comes near, the stored charge at nearby crossing points changes, and the controller calculates the touch position from those changes." (https://whitescreen.work/touch-interactive/how-touchscreens-work/)
  - ieee.org: "when a conductive object such as a bare finger approaches the surface, it disturbs the electrostatic field at the grid intersection, and the controller triangulates the contact position from the magnitude of capacitance changes across multiple electrodes." (https://technav.ieee.org/topic/touch-sensitive-screens/)
- A small chip called a touch controller scans the sensor many times per second and calculates the X and Y position of each touch.
  - things-embedded.com: "It scans the sensor, typically 100 times a second or more, filters out electrical noise, works out the position of each touch and reports it to the computer." (https://things-embedded.com/us/faq/how-do-touch-screens-work)
  - whitescreen.work: "A touch controller is a small chip that scans the sensor, filters out noise, decides which readings are real contacts and assigns each one an identity so it can be followed as it moves." (https://whitescreen.work/touch-interactive/how-touchscreens-work/)

**6.** Your skin carries electricity too. That's what makes the grid notice you.
- A human finger can close an electrical circuit because the human body conducts electricity.
  - mit.edu: "Human beings are good conductors, explains Neil Gershenfeld, director of MIT's Center for Bits and Atoms, so using our fingers to close an electrical circuit makes it very easy to detect human touch with high fidelity." (https://engineering.mit.edu/ask-an-engineer/how-do-touch-sensitive-screens-work)
  - things-embedded.com: "Capacitive screens respond to the electrical conductivity of skin, not its temperature." (https://things-embedded.com/us/faq/how-do-touch-screens-work)

**7.** A chip scans the grid many times a second, then finds your touch.
- A small chip called a touch controller scans the sensor many times per second and calculates the X and Y position of each touch.
  - things-embedded.com: "It scans the sensor, typically 100 times a second or more, filters out electrical noise, works out the position of each touch and reports it to the computer." (https://things-embedded.com/us/faq/how-do-touch-screens-work)
  - whitescreen.work: "A touch controller is a small chip that scans the sensor, filters out noise, decides which readings are real contacts and assigns each one an identity so it can be followed as it moves." (https://whitescreen.work/touch-interactive/how-touchscreens-work/)

**8.** Two fingertips land, two points glow, and the phone knows both.
- A small chip called a touch controller scans the sensor many times per second and calculates the X and Y position of each touch.
  - things-embedded.com: "It scans the sensor, typically 100 times a second or more, filters out electrical noise, works out the position of each touch and reports it to the computer." (https://things-embedded.com/us/faq/how-do-touch-screens-work)
  - whitescreen.work: "A touch controller is a small chip that scans the sensor, filters out noise, decides which readings are real contacts and assigns each one an identity so it can be followed as it moves." (https://whitescreen.work/touch-interactive/how-touchscreens-work/)
- The operating system translates the touch coordinates into actions like a mouse click or a multi-finger gesture.
  - things-embedded.com: "The driver in the operating system then treats those coordinates like a mouse click, or as several fingers at once for gestures." (https://things-embedded.com/us/faq/how-do-touch-screens-work)
  - whitescreen.work: "The device's operating system then turns the stream of positions into events. When several contact points are tracked together, the software can recognize pinches, swipes and rotations, which is the subject of multi-touch gestures." (https://whitescreen.work/touch-interactive/how-touchscreens-work/)

**9.** Ever sworn at your phone in thick gloves? The glove keeps your charge off that grid.
- When a finger touches a capacitive screen, it changes the stored electrical charge at nearby electrode crossing points.
  - whitescreen.work: "When a finger comes near, the stored charge at nearby crossing points changes, and the controller calculates the touch position from those changes." (https://whitescreen.work/touch-interactive/how-touchscreens-work/)
  - ieee.org: "when a conductive object such as a bare finger approaches the surface, it disturbs the electrostatic field at the grid intersection, and the controller triangulates the contact position from the magnitude of capacitance changes across multiple electrodes." (https://technav.ieee.org/topic/touch-sensitive-screens/)
- Ordinary thick gloves block a capacitive touchscreen because they insulate the finger from the screen's electrical field.
  - things-embedded.com: "Most gloves insulate the finger. A capacitive screen needs a conductive touch, so thick gloves block it unless the controller has a glove mode." (https://things-embedded.com/us/faq/how-do-touch-screens-work)
  - hp.com: "Capacitive touchscreens typically don't work with regular gloves, but some offer specialized gloves or styluses for compatibility." (https://www.hp.com/us-en/tech-takes/monitors/explainer/how-do-touch-screens-work.html)
