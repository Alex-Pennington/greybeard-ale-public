# greybeard-ale

> **Archived. This repository is read-only.** Work continues in **[mARScom](https://github.com/Alex-Pennington/mARScom)**, the project index.
> Its code now lives in these repos:
> - [mARScom-modem](https://github.com/Alex-Pennington/mARScom-modem): DSP, the 110A modem and the Appendix A, C and D waveforms
> - [mARScom-link](https://github.com/Alex-Pennington/mARScom-link): ALE, LQA, the STANAG 5066 node, CAS, DTS, ARQ and SIS
> - [mARScom-station](https://github.com/Alex-Pennington/mARScom-station): radio drivers, scanner, capture, scheduling, controller, transmit interlocks and deployment
> - [mARScom-web](https://github.com/Alex-Pennington/mARScom-web): the operator terminal (formerly gale-web)
>
> Report problems in the [mARScom issues](https://github.com/Alex-Pennington/mARScom/issues).

The station software of **MARSCOM APP**, the Military Amateur Radio Station Communications Appliance.

**Start here: [marscom.app](https://marscom.app)** · Project index: [mars-suite](https://github.com/Alex-Pennington/mars-suite) · Questions and problems: [mars-suite issues](https://github.com/Alex-Pennington/mars-suite/issues)

**About this repository.** [greybeard-ale-public](https://github.com/Alex-Pennington/greybeard-ale-public) is a snapshot of private development. The code is developed in a private repository and copied here from time to time, one commit per snapshot, without the private history. Development moves to this public repository at the first release.

---

## What it is

The radio side of the appliance, run headless on the station computer:

- **ALE**: 2G ALE (MIL-STD-188-141B) scan, call and link. 3G ALE (STANAG 4538) bursts are recognized and typed, not decoded.
- **Data modems**: MIL-STD-188-110A, the 110D Appendix D receiver and Appendix A LAN interface, and a 110B Appendix C receiver. STANAG 5066 sits on top.
- **Digital voice**: Codec2 is the test voice coder, between our own units; it is vendored with the modem. MELPe voice is supported, but the MELPe code is **not included**; MARS members add it to their own station.
- **Operator terminal**: gale-web, the station's operator screen, a kiosk web app driven from the keyboard. See the [screenshots](https://marscom.app/screenshots) and [tutorials](https://marscom.app/tutorials/).
- **Station tools**: deploy, image and test tools for the appliance.

The message core that sits beside it is [phoenix_nest_mars](https://github.com/Alex-Pennington/phoenix_nest_mars).

**Why it looks like a terminal:** the operator screen is the thinnest layer on top of the ALE, modem and controller layers, and it is text so that one script can test every change. See [docs/why-a-terminal.md](docs/why-a-terminal.md).

## How to get a station (alpha)

You don't need to build anything to join the alpha.

1. **Sign up** at [marscom.app](https://marscom.app).
2. **Use a spare device.** A Raspberry Pi or a PC kept just for the station. Never your everyday computer.
3. **Set it up from your status page.** Once you are approved, your page on marscom.app gives you one setup step for your device.
4. **We run the checks.** The results appear on your status page.

## Build (developers)

```
cmake -S . -B build && cmake --build build
```

## Layout

| Path | What it holds |
|------|---------------|
| `src/` | The station programs (ALE receive, scan, link and the rest) |
| `apps/gale-web/` | The operator terminal |
| `third_party/m110-modem/` | MIL-STD-188-110A modem, 110D receiver and LAN interface, vendored Codec2 |
| `third_party/m110b-appc/` | MIL-STD-188-110B Appendix C (STANAG 4539) receiver |
| `third_party/openALE/` | 2G ALE receive path ([openALE](https://github.com/dl3hc/openALE), MIT) |
| `deploy/`, `image/`, `templates/` | Station deploy and image tools |
| `scripts/`, `tools/` | Station install, run and test scripts and Python tools |
| `firmware/` | GPS PPS timer for the Arduino UNO R4 |
| `tutorial/` | Storyboards for the operator tutorials |
| `tests/`, `measurements/`, `results/` | Tests and recorded results |
| `docs/`, `plans/`, `ROADMAP.md`, `PROGRESS.md` | Design notes, roadmap and progress log |

## Issues

All questions and bug reports go in **[mars-suite issues](https://github.com/Alex-Pennington/mars-suite/issues)**, the one place for every part of the station. Please don't open issues here.

## Licence

GPL-3.0. See [LICENSE](LICENSE). Third-party code under `third_party/` keeps its own licence.

**Developer:** Alex Pennington, KY4OLB
