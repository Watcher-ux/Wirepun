# Results

- **signal:** 38 PASS, 3 PARTIAL of 41
- **simple:** 3 PASS, 2 PARTIAL of 5
- **message:** 46 PASS, 1 PARTIAL of 47

| Place | Entry | Name | Best | First try | Talk | Listen | Rows | Notes |
|---|---|---|---|---|---|---|---|---|
| 1 1 | em4100 | RFID EM4100 | **PASS** | PASS | 20/20 | 20/20 | 44 | one program both ways |
| 1 2 | swim | STM8 SWIM bus | **PASS** | PASS | 20/20 | 20/20 | 31 | own reader |
| 1 3 | dmx512 | Digital MultipleX 512 | **PASS** | PASS | 20/20 | 20/20 | 17 | one program both ways |
| 1 4 | miller | Miller encoding | **PASS** | PASS | 20/20 | 20/20 | 37 |  |
| 1 5 | rc_encode | Remote control encoder | **PASS** | PASS | 20/20 | 20/20 | 149 |  |
| 1 6 | microwire | Microwire | **PASS** | PASS | 20/20 | 20/20 | 27 | one program both ways |
| 1 7 | lpc | Low Pin Count | **PARTIAL** | PARTIAL | 20/20 | 20/20 | 104 | slowed down: clock fixed at 33 MHz, 15 ns a level; the chip needs 50 ns; own reader |
| 1 8 | cec | HDMI-CEC | **PASS** | PASS | 20/20 | 20/20 | 25 |  |
| 1 9 | t55xx | RFID T55xx | **PASS** | PASS | 20/20 | 20/20 | 41 | one program both ways |
| 1 10 | maple_bus | SEGA Maple bus | **PASS** | PASS | 20/20 | 20/20 | 36 | one program both ways |
| 1 11 | rgb_led_ws281x | RGB LED string decoder (WS281x) | **PASS** | PASS | 20/20 | 20/20 | 5 | one program both ways |
| 1 12 | usb_power_delivery | USB Power Delivery | **PASS** | PASS | 20/20 | 20/20 | 400 | one program both ways |
| 1 13 | dali | Digital Addressable Lighting Interface | **PASS** | PASS | 20/20 | 20/20 | 43 | one program both ways |
| 1 14 | sdcard_sd | Secure Digital card (SD mode) | **PASS** | PASS | 20/20 | 20/20 | 75 | one program both ways |
| 1 15 | swd | Serial Wire Debug | **PASS** | PASS | 20/20 | 20/20 | 62 | one program both ways |
| 1 16 | qi | Qi charger protocol | **PASS** | PASS | 20/20 | 20/20 | 68 | one program both ways |
| 1 17 | avr_pdi | Atmel Program and Debug Interface | **PASS** | PASS | 20/20 | 20/20 | 218 | one program both ways |
| 1 18 | dsi | Digital Serial Interface | **PASS** | PASS | 20/20 | 20/20 | 10 | one program both ways; own reader |
| 1 19 | ir_rc5 | IR RC-5 | **PASS** | PASS | 20/20 | 20/20 | 18 | one program both ways |
| 1 20 | spdif | Sony/Philips Digital Interface Format | **PASS** | PASS | 20/20 | 20/20 | 78 | one program both ways; own reader |
| 1 21 | stepper_motor | Stepper motor position / speed | **PASS** | PASS | 20/20 | 20/20 | 348 | one program both ways |
| 1 22 | ir_nec | IR NEC | **PASS** | PASS | 20/20 | 20/20 | 91 | one program both ways; own reader |
| 1 23 | sda2506 | Siemens SDA 2506-5 | **PASS** | PASS | 20/20 | 20/20 | 39 | one program both ways |
| 1 24 | tdm_audio | Time division multiplex audio | **PASS** | PASS | 20/20 | 20/20 | 30 | one program both ways |
| 1 25 | seven_segment | 7-segment display | **PARTIAL** | PARTIAL | 20/20 | 20/20 | 472 | more bits passed between host and chip than the message has, so the host did part of the signal's work |
| 1 26 | dcf77 | DCF77 time protocol | **PASS** | PASS | 20/20 | 20/20 | 31 | one program both ways |
| 1 27 | ook | On-off keying | **PASS** | PASS | 20/20 | 20/20 | 191 | one program both ways |
| 1 28 | aud | Advanced User Debugger | **PARTIAL** | PARTIAL | 20/20 | 20/20 | 370 | more bits passed between host and chip than the message has, so the host did part of the signal's work |
| 1 29 | onewire_link | 1-Wire serial communication bus (link layer) | **PASS** | PASS | 20/20 | 20/20 | 48 | one program both ways |
| 1 30 | can | Controller Area Network | **PASS** | PASS | 20/20 | 20/20 | 113 | one program both ways |
| 1 31 | st7735 | Sitronix ST7735 | **PASS** | PASS | 20/20 | 20/20 | 13 | one program both ways |
| 1 32 | ir_rc6 | IR RC-6 | **PASS** | PASS | 20/20 | 20/20 | 27 | one program both ways; own reader |
| 1 33 | mdio | Management Data Input/Output | **PASS** | PASS | 20/20 | 20/20 | 62 | one program both ways |
| 1 34 | wiegand | Wiegand interface | **PASS** | PASS | 20/20 | 20/20 | 22 | one program both ways |
| 1 35 | morse | Morse code | **PASS** | PASS | 20/20 | 20/20 | 207 |  |
| 1 36 | graycode | Gray code and rotary encoder | **PASS** | PASS | 20/20 | 20/20 | 212 | one program both ways |
| 1 37 | parallel | Parallel sync bus | **PARTIAL** | PARTIAL | 20/20 | 20/20 | 438 | more bits passed between host and chip than the message has, so the host did part of the signal's work |
| 1 38 | em4305 | RFID EM4205/EM4305 | **PASS** | PASS | 20/20 | 20/20 | 67 | one program both ways |
| 1 39 | ac97 | Audio Codec '97 | **PARTIAL** | PARTIAL | 20/20 | 20/20 | 32 | slowed down: clock fixed at 12.288 MHz, 41 ns a level; the chip needs 50 ns |
| 1 40 | i2s | Integrated Interchip Sound | **PASS** | PASS | 20/20 | 20/20 | 42 | one program both ways |
| 1 41 | pwm | Pulse-width modulation | **PASS** | PASS | 20/20 | 20/20 | 97 | one program both ways; own reader |
| 1 42 | flexray | FlexRay | **PASS** | PASS | 20/20 | 20/20 | 22 | one program both ways |
| 1 43 | am230x | Aosong AM230x/DHTxx/RHTxx | **PASS** | PASS | 20/20 | 20/20 | 28 | one program both ways |
| 1 44 | jtag | Joint Test Action Group (IEEE 1149.1) | **PASS** | PASS | 20/20 | 20/20 | 76 | one program both ways |
| 1 45 | iec | Commodore bus | **PASS** | PASS | 20/20 | 20/20 | 75 | one program both ways |
| 1 46 | tlc5620 | Texas Instruments TLC5620 | **PASS** | PASS | 20/20 | 20/20 | 25 | one program both ways |
| 2 1 | arm_etmv3 | ARM Embedded Trace Macroblock v3 | **PASS** | PASS | 20/20 | 20/20 | 12 | one program both ways |
| 2 2 | nunchuk | Nintendo Wii Nunchuk | **PASS** | PASS | 20/20 | 20/20 | 330 | one program both ways |
| 2 3 | amulet_ascii | Amulet LCD ASCII | **PASS** | PASS | 20/20 | 20/20 | 31 |  |
| 2 4 | hdcp | HDCP over HDMI | **PASS** | PASS | 20/20 | 20/20 | 330 | one program both ways |
| 2 5 | enc28j60 | Microchip ENC28J60 | **PASS** | PASS | 20/20 | 20/20 | 138 | one program both ways |
| 2 6 | xfp | 10 Gigabit Small Form Factor Pluggable Module (XFP) | **PASS** | PASS | 20/20 | 20/20 | 330 | one program both ways |
| 2 7 | mlx90614 | Melexis MLX90614 | **PASS** | PASS | 20/20 | 20/20 | 330 | one program both ways; own reader |
| 2 8 | adf435x | Analog Devices ADF4350/1 | **PASS** | PASS | 20/20 | 20/20 | 75 | one program both ways |
| 2 9 | avr_isp | AVR In-System Programming | **PASS** | PASS | 20/20 | 20/20 | 250 | one program both ways |
| 2 10 | ds243x | Maxim DS2432/3 | **PASS** | PASS | 20/20 | 20/20 | 116 | one program both ways |
| 2 11 | spiflash | SPI flash/EEPROM chips | **PASS** | PASS | 20/20 | 20/20 | 162 | one program both ways |
| 2 12 | rgb_led_spi | RGB LED string decoder (SPI) | **PASS** | PASS | 20/20 | 20/20 | 75 | one program both ways |
| 2 13 | nrf24l01 | Nordic Semiconductor nRF24L01(+) | **PASS** | PASS | 20/20 | 20/20 | 152 | one program both ways |
| 2 14 | adns5020 | Avago ADNS-5020 | **PASS** | PASS | 20/20 | 20/20 | 32 | one program both ways |
| 2 15 | mxc6225xu | MEMSIC MXC6225XU | **PASS** | PASS | 20/20 | 20/20 | 330 | one program both ways |
| 2 16 | ade77xx | Analog Devices ADE77xx | **PASS** | PASS | 20/20 | 20/20 | 154 | one program both ways |
| 2 17 | nes_gamepad | Nintendo Entertainment System gamepad | **PASS** | PASS | 20/20 | 20/20 | 7 | one program both ways |
| 2 18 | ssi32 | Synchronous Serial Interface (32bit) | **PASS** | PASS | 20/20 | 20/20 | 77 |  |
| 2 19 | pan1321 | Panasonic PAN1321 | **PASS** | PASS | 20/20 | 20/20 | 50 | one program both ways |
| 2 20 | cc1101 | Texas Instruments CC1101 | **PASS** | PASS | 20/20 | 20/20 | 150 | one program both ways |
| 2 21 | jtag_ejtag | Joint Test Action Group / EJTAG (MIPS) | **PASS** | PASS | 20/20 | 20/20 | 76 | one program both ways |
| 2 22 | onewire_network | 1-Wire serial communication bus (network layer) | **PASS** | PASS | 20/20 | 20/20 | 238 | one program both ways |
| 2 23 | rtc8564 | Epson RTC-8564 JE/NB | **PASS** | PASS | 20/20 | 20/20 | 330 | one program both ways |
| 2 24 | pca9571 | NXP PCA9571 | **PASS** | PASS | 20/20 | 20/20 | 330 | one program both ways |
| 2 25 | ds28ea00 | Maxim DS28EA00 1-Wire digital thermometer | **PASS** | PASS | 20/20 | 20/20 | 158 | one program both ways |
| 2 26 | arm_tpiu | ARM Trace Port Interface Unit | **PASS** | PASS | 20/20 | 20/20 | 12 | one program both ways |
| 2 27 | jtag_stm32 | Joint Test Action Group / ST STM32 | **PASS** | PASS | 20/20 | 20/20 | 98 | one program both ways |
| 2 28 | arm_itm | ARM Instrumentation Trace Macroblock | **PASS** | PASS | 20/20 | 20/20 | 12 | one program both ways |
| 2 29 | ds1307 | Dallas DS1307 | **PASS** | PASS | 20/20 | 20/20 | 330 | one program both ways |
| 2 30 | lm75 | National LM75 | **PASS** | PASS | 20/20 | 20/20 | 330 | one program both ways |
| 2 31 | cfp | 100 Gigabit C form-factor pluggable | **PASS** | PASS | 20/20 | 20/20 | 61 | one program both ways |
| 2 32 | eeprom93xx | 93xx Microwire EEPROM | **PASS** | PASS | 20/20 | 20/20 | 67 | one program both ways |
| 2 33 | ds2408 | Maxim DS2408 | **PASS** | PASS | 20/20 | 20/20 | 170 | one program both ways |
| 2 34 | lin | Local Interconnect Network | **PASS** | PASS | 20/20 | 20/20 | 40 | one program both ways |
| 2 35 | atsha204a | Microchip ATSHA204A | **PASS** | PASS | 20/20 | 20/20 | 248 | one program both ways |
| 2 36 | x2444m | Xicor X2444M/P | **PASS** | PASS | 20/20 | 20/20 | 41 | one program both ways |
| 2 37 | sdcard_spi | Secure Digital card (SPI mode) | **PARTIAL** | PARTIAL | 18/20 | 20/20 | 512 | only listening works |
| 2 38 | max7219 | Maxim MAX7219/MAX7221 | **PASS** | PASS | 20/20 | 20/20 | 16 | one program both ways |
| 2 39 | rfm12 | HopeRF RFM12 | **PASS** | PASS | 20/20 | 20/20 | 152 | one program both ways |
| 2 40 | eeprom24xx | 24xx I²C EEPROM | **PASS** | PASS | 20/20 | 20/20 | 330 | one program both ways |
| 2 41 | modbus | Modbus RTU over RS232/RS485 | **PASS** | PASS | 20/20 | 20/20 | 56 | one program both ways |
| 2 42 | tca6408a | Texas Instruments TCA6408A | **PASS** | PASS | 20/20 | 20/20 | 330 | one program both ways |
| 2 43 | edid | Extended Display Identification Data | **PASS** | PASS | 20/20 | 20/20 | 330 | one program both ways |
| 2 44 | usb_request | Universal Serial Bus (LS/FS) transaction/request | **PASS** | PASS | 20/20 | 20/20 | 426 |  |
| 2 45 | ook_oregon | Oregon Scientific | **PASS** | PASS | 20/20 | 20/20 | 67 | one program both ways |
| 2 46 | mrf24j40 | Microchip MRF24J40 | **PASS** | PASS | 20/20 | 20/20 | 45 | one program both ways |
| 2 47 | midi | Musical Instrument Digital Interface | **PASS** | PASS | 20/20 | 20/20 | 12 | one program both ways |
