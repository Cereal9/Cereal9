<div align="center">

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/Cereal9/Cereal9/main/assets/banner-dark.svg">
  <source media="(prefers-color-scheme: light)" srcset="https://raw.githubusercontent.com/Cereal9/Cereal9/main/assets/banner-light.svg">
  <img alt="Cesar Real, Developer, Systems and Embedded" src="https://raw.githubusercontent.com/Cereal9/Cereal9/main/assets/banner-dark.svg" width="100%">
</picture>

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/Cereal9/Cereal9/main/assets/logic-dark.svg">
  <source media="(prefers-color-scheme: light)" srcset="https://raw.githubusercontent.com/Cereal9/Cereal9/main/assets/logic-light.svg">
  <img width="100%" alt="Logic analyzer capture of a UART line sending: Hello, I'm Cesar" src="https://raw.githubusercontent.com/Cereal9/Cereal9/main/assets/logic-dark.svg">
</picture>

<br>

[![LinkedIn](https://img.shields.io/badge/LinkedIn-0077B6?style=flat-square&logo=linkedin&logoColor=white&labelColor=0077B6)](https://linkedin.com/in/cesarreal1)
<!-- TODO: uncomment and fill in to add email and résumé chips next to LinkedIn.
[![Email](https://img.shields.io/badge/Email-161B22?style=flat-square&logo=maildotru&logoColor=48CAE4&labelColor=161B22)](mailto:YOUR_EMAIL)
[![Résumé](https://img.shields.io/badge/R%C3%A9sum%C3%A9-161B22?style=flat-square&logo=readdotcv&logoColor=48CAE4&labelColor=161B22)](YOUR_RESUME_PDF_URL)
-->

<!-- TODO: uncomment and edit to say what you're looking for.
<sub>Open to full-time embedded firmware roles starting YOUR_DATE.</sub>
-->

</div>

<br>

## About

```c
struct Developer {
    const char *name;
    const char *role;
    const char *focus[3];
    const char *toolchain;
};

static const struct Developer me = {
    .name      = "Cesar Real",
    .role      = "Embedded Software Developer",
    .focus     = { "Bare-Metal Firmware", "FPGA and SoC Design", "Systems Programming" },
    .toolchain = "C, GCC, Make, Linux, and a logic analyzer"
};
```

I write register-level C for microcontrollers, with no HAL and no external libraries,
and build the protocol layers underneath it by hand. BS in Computer Engineering with a
mathematics minor from North Central College. Happiest somewhere between a datasheet
and an oscilloscope trace.

<br>

## Stack

**Languages**

![C](https://img.shields.io/badge/C-161B22?style=flat-square&labelColor=161B22&logo=c&logoColor=48CAE4)
![C++](https://img.shields.io/badge/C++-161B22?style=flat-square&labelColor=161B22&logo=cplusplus&logoColor=48CAE4)
![Python](https://img.shields.io/badge/Python-161B22?style=flat-square&labelColor=161B22&logo=python&logoColor=48CAE4)
![Bash](https://img.shields.io/badge/Bash-161B22?style=flat-square&labelColor=161B22&logo=gnubash&logoColor=48CAE4)
![Assembly](https://img.shields.io/badge/Assembly-161B22?style=flat-square&labelColor=161B22)
![VHDL](https://img.shields.io/badge/VHDL-161B22?style=flat-square&labelColor=161B22)

**Embedded and Hardware**

![STM32](https://img.shields.io/badge/STM32-161B22?style=flat-square&labelColor=161B22&logo=stmicroelectronics&logoColor=48CAE4)
![ARM Cortex-M](https://img.shields.io/badge/ARM%20Cortex--M-161B22?style=flat-square&labelColor=161B22&logo=arm&logoColor=48CAE4)
![Embedded Linux](https://img.shields.io/badge/Embedded%20Linux-161B22?style=flat-square&labelColor=161B22&logo=linux&logoColor=48CAE4)
![Buildroot](https://img.shields.io/badge/Buildroot-161B22?style=flat-square&labelColor=161B22)
![RTOS](https://img.shields.io/badge/RTOS-161B22?style=flat-square&labelColor=161B22)
![Vivado](https://img.shields.io/badge/Vivado-161B22?style=flat-square&labelColor=161B22)
![Quartus](https://img.shields.io/badge/Quartus-161B22?style=flat-square&labelColor=161B22&logo=intel&logoColor=48CAE4)
![FPGA](https://img.shields.io/badge/FPGA-161B22?style=flat-square&labelColor=161B22)

**Tools**

![Git](https://img.shields.io/badge/Git-161B22?style=flat-square&labelColor=161B22&logo=git&logoColor=48CAE4)
![GitHub](https://img.shields.io/badge/GitHub-161B22?style=flat-square&labelColor=161B22&logo=github&logoColor=48CAE4)
![GCC](https://img.shields.io/badge/GCC-161B22?style=flat-square&labelColor=161B22&logo=gnu&logoColor=48CAE4)
![Make](https://img.shields.io/badge/Make-161B22?style=flat-square&labelColor=161B22)
![IAR](https://img.shields.io/badge/IAR-161B22?style=flat-square&labelColor=161B22)
![J-Link](https://img.shields.io/badge/J--Link-161B22?style=flat-square&labelColor=161B22)
![Saleae Logic](https://img.shields.io/badge/Saleae%20Logic-161B22?style=flat-square&labelColor=161B22)

<br>

## Projects

<!-- TODO: rename each project, link it (repo, write-up, or demo), and add a scope
     capture, logic-analyzer screenshot, or hardware photo where you have one.
     Delete any row that doesn't apply. -->

| Project | What it does | Built with |
| :--- | :--- | :--- |
| **Bare-metal protocol drivers** | I2C, SPI and USART drivers written at the register level, with no HAL, running as non-blocking state machines | C, STM32, ARM Cortex-M |
| **FPGA SoC design** | Custom logic in VHDL on a Cyclone V, alongside embedded Linux on the HPS | VHDL, Quartus, Buildroot |
| **Thread pool in C** | Multithreaded work queue for systems programming | C, pthreads, Linux |

<br>

## Experience

| Role | Where | When | What |
| :--- | :--- | :--- | :--- |
| Engineering Intern | Phase 3D, Chicago IL | 2026 to present | Non-blocking bare-metal STM32 firmware at the register level, concurrent protocol state machines, I2C and USART and SPI written from scratch |
| Electronics Technician | TBR Electronics, Romeoville IL | 2025 | Signal integrity and hardware debug across 50+ assemblies, 20% better test pass rates, prototype PCB assembly for ITAR-compliant systems |

<br>

## Stats

<div align="center">

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/Cereal9/Cereal9/main/assets/scope-dark.svg">
  <source media="(prefers-color-scheme: light)" srcset="https://raw.githubusercontent.com/Cereal9/Cereal9/main/assets/scope-light.svg">
  <img width="100%" alt="Oscilloscope trace of weekly GitHub contributions over the last year" src="https://raw.githubusercontent.com/Cereal9/Cereal9/main/assets/scope-dark.svg">
</picture>

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/Cereal9/Cereal9/main/assets/langs-dark.svg">
  <source media="(prefers-color-scheme: light)" srcset="https://raw.githubusercontent.com/Cereal9/Cereal9/main/assets/langs-light.svg">
  <img height="165" alt="Top languages" src="https://raw.githubusercontent.com/Cereal9/Cereal9/main/assets/langs-dark.svg">
</picture>
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/Cereal9/Cereal9/main/assets/focus-dark.svg">
  <source media="(prefers-color-scheme: light)" srcset="https://raw.githubusercontent.com/Cereal9/Cereal9/main/assets/focus-light.svg">
  <img height="165" alt="Current focus" src="https://raw.githubusercontent.com/Cereal9/Cereal9/main/assets/focus-dark.svg">
</picture>

</div>

<br>

<div align="center">
<sub>Always building, breaking, and learning from the process.</sub>
</div>
