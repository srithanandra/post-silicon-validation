# Product Requirements Document: Post-Silicon Validation

**Document Status:** Draft v0.1
**Author:** [Your Name]
**Date:** July 9, 2026

---

## 1. Overview

### 1.1 Summary
Post-Silicon Validation is an application that verifies whether a physical microprocessor sample behaves in accordance with its published datasheet. The tool connects to a target chip via a debug probe, exercises documented features (registers, peripherals, electrical/timing behavior where measurable, boot behavior, memory maps, etc.), and reports pass/fail results against datasheet-derived expectations.

### 1.2 Problem Statement
Manufacturers publish datasheets specifying register maps, peripheral behavior, memory layout, clock/reset behavior, and electrical characteristics. Silicon that ships doesn't always match the datasheet exactly (silicon errata, revision differences, counterfeit/re-marked parts, or manufacturing defects). Engineers currently validate this manually or with ad-hoc scripts. There is no repeatable, extensible framework for systematically checking a chip against its own datasheet.

### 1.3 Goal
Build an application that:
1. Encodes datasheet specifications (register values, memory map, peripheral behavior, identifiers) as machine-checkable test definitions.
2. Connects to real hardware via a standard debug probe.
3. Executes those checks against the physical part.
4. Produces a clear validation report (pass/fail/undetermined per requirement, with evidence).

### 1.4 Initial Test Target
- **MCU:** STM32F103C8T6 (Arm Cortex-M3, "Blue Pill"-class part)
- **Debug Probe:** ST-Link V2
- **Interface:** SWD (Serial Wire Debug)

This pairing is chosen because the datasheet and reference manual are public, the part is cheap and widely available for bench testing, and ST-Link V2 + SWD is a well-supported, well-documented debug path (via OpenOCD, pyOCD, STM32CubeProgrammer, etc.).

---

## 2. Goals and Non-Goals

### 2.1 Goals
- Provide a repeatable, automated way to check a physical chip against datasheet claims.
- Support the STM32F103C8T6 + ST-Link V2 as the first validated target, with an architecture that generalizes to other Arm Cortex-M parts and other debug probes later.
- Cover, at minimum: device identification, memory map, register reset values, clock configuration, and core peripheral behavior (GPIO, at minimum; UART/Timer/ADC as stretch).
- Produce a human-readable report and a machine-readable (JSON) result artifact per run.
- Make test definitions declarative/data-driven so new checks can be added without touching core application code.

### 2.2 Non-Goals (for v1)
- Full electrical/analog characterization (voltage tolerances, exact timing at ns-level, thermal behavior) — out of scope unless the probe/setup can measure it. Flagged as a needs-decision item below.
- Formal silicon fault/defect diagnosis or root-causing *why* a mismatch occurs.
- Automated counterfeit detection as a primary use case (may fall out naturally from ID checks, but isn't the design target).
- Support for non-Arm architectures or non-ST debug probes in v1.
- Production/manufacturing-line throughput requirements (e.g., testing thousands of units/hour) — v1 is a bench/engineering tool.

---

## 3. Assumptions Requiring Your Confirmation

Since this PRD is being drafted from a short brief, the following assumptions are baked in. Please confirm or correct:

1. **"Datasheet" scope**: We're treating both the STM32F103C8 datasheet *and* the STM32F1 reference manual (RM0008) as the source of truth, since the datasheet alone doesn't fully specify register-level behavior — the reference manual does. Confirm this is acceptable.
2. **Host platform**: Assumed the application runs on a PC (Windows/Linux/macOS) connected to the ST-Link V2 over USB, not on embedded/standalone hardware.
3. **Debug transport library**: Assumed we'll build on an existing open-source SWD/debug stack (e.g., pyOCD or OpenOCD) rather than writing a raw ST-Link USB driver from scratch, to save significant time. This is a build vs. buy decision — flagged in Section 8.
4. **Test depth for v1**: Assumed v1 targets *digital/functional* correctness (registers, memory, peripheral behavior) rather than analog/electrical parametrics, since electrical characterization needs additional bench equipment (oscilloscope, precision power supply, etc.) beyond ST-Link V2.
5. **Single-unit vs. fleet testing**: Assumed v1 tests one connected chip at a time (engineering/bench use), not a multi-unit production test fixture.

---

## 4. Users and Use Cases

### 4.1 Primary User
Hardware/firmware validation engineer who has physical silicon on a bench and wants to confirm it matches datasheet-specified behavior.

### 4.2 Key Use Cases
- **UC1:** Engineer receives a new batch of STM32F103C8T6 chips and wants to confirm they identify correctly (device ID, revision ID, flash size register) before use.
- **UC2:** Engineer wants to confirm reset-state register values match the reference manual across a set of peripherals.
- **UC3:** Engineer wants to run a scripted regression test after modifying board hardware, to confirm the chip still behaves as documented.
- **UC4:** Engineer wants a shareable report (e.g., PDF/HTML/JSON) documenting validation results for a given chip/board sample.

---

## 5. Functional Requirements

### 5.1 Connectivity
- FR1.1: The application shall detect a connected ST-Link V2 probe over USB.
- FR1.2: The application shall establish an SWD connection to the target STM32F103C8T6.
- FR1.3: The application shall support halting, resetting, and resuming the target core.
- FR1.4: The application shall handle and clearly report connection failures (no probe found, no target found, target locked/protected, etc.).

### 5.2 Datasheet Model / Test Definitions
- FR2.1: The application shall represent datasheet/reference-manual facts (register addresses, reset values, bit-field meanings, memory map regions) as structured, human-editable data (e.g., YAML/JSON), separate from application logic.
- FR2.2: The application shall support defining a "check" as: a target (register/memory address/peripheral), an expected value or range/condition, and a reference to the datasheet section it derives from.
- FR2.3: The application shall allow checks to be grouped (e.g., "Identification," "Memory Map," "RCC/Clocks," "GPIO") and run selectively by group.

### 5.3 Validation Checks (v1 scope)
- FR3.1 **Device identity**: Read and verify DBGMCU_IDCODE (device ID + revision ID) against expected values for STM32F103C8T6.
- FR3.2 **Memory map**: Verify Flash size register content and confirm expected Flash/SRAM address ranges are readable/writable as documented (e.g., 64KB Flash, 20KB SRAM for the C8 variant).
- FR3.3 **Reset register values**: For a defined set of peripheral registers (starting with RCC, GPIO, and a couple of others), read post-reset values and compare to reference manual reset values.
- FR3.4 **Clock configuration**: Verify default clock source (HSI) and ability to switch/verify PLL configuration matches documented behavior.
- FR3.5 **GPIO functional test**: Configure a GPIO pin per documented mode (e.g., output push-pull), drive it, and verify state (may require a loopback wire or second probe channel — flagged as an open question in Section 8).
- FR3.6 (stretch): UART loopback test, timer count verification, ADC reference reading — only if time allows in v1.

### 5.4 Execution & Reporting
- FR4.1: The application shall run a full suite or a selected subset of checks in a single command/action.
- FR4.2: The application shall report each check's status as PASS, FAIL, or INDETERMINATE (e.g., couldn't read, ambiguous datasheet spec), with the actual vs. expected value and a datasheet/reference-manual citation.
- FR4.3: The application shall produce a human-readable summary report (e.g., Markdown or HTML) and a machine-readable JSON results file per run.
- FR4.4: The application shall timestamp and version each run's report, including which datasheet/reference-manual revision was used to define the checks.

### 5.5 Extensibility
- FR5.1: The architecture shall separate the "probe/transport layer" from the "check engine" from the "datasheet data" so a new MCU or new probe can be added without a rewrite.
- FR5.2: Adding a new check for the same MCU shall not require recompiling/rebuilding the application (data-driven).

---

## 6. Non-Functional Requirements

- NFR1 **Reliability**: A failed or flaky USB/SWD connection shall be retried a bounded number of times and reported clearly rather than silently passing/failing.
- NFR2 **Traceability**: Every check result shall be traceable to a specific datasheet/reference-manual section/page/table so a human can audit disagreements.
- NFR3 **Safety**: The application shall avoid writes that could brick the target (e.g., flash option bytes, readout protection) unless explicitly and separately confirmed by the user.
- NFR4 **Portability**: v1 should run on at least one of Windows or Linux; cross-platform is a plus but not a hard v1 requirement (confirm your primary dev OS).
- NFR5 **Performance**: A full v1 check suite should complete in well under a minute for a single chip (bench tool, not a hard real-time constraint).

---

## 7. High-Level Architecture (Proposed)

```
+----------------------+
|  Datasheet Model      |  YAML/JSON: registers, memory map,
|  (data, not code)      |  expected values, citations
+----------+-----------+
           |
+----------v-----------+
|  Check Engine          |  Loads datasheet model, runs checks,
|                        |  produces structured results
+----------+-----------+
           |
+----------v-----------+
|  Debug Transport Layer|  Wraps pyOCD/OpenOCD (or equivalent)
|  (SWD via ST-Link V2) |  to read/write memory & registers
+----------+-----------+
           |
+----------v-----------+
|  Reporting Layer       |  JSON + human-readable (MD/HTML) report
+------------------------+
```

**Key build-vs-buy decision:** use an existing debug stack (pyOCD, OpenOCD, or STM32CubeProgrammer CLI) as the transport layer rather than writing raw ST-Link USB protocol handling. This significantly de-risks v1 timeline. Flagged for your confirmation in Section 8.

---

## 8. Open Questions / Decisions Needed

1. **Debug stack choice**: pyOCD (Python, easy to integrate/scriptable) vs. OpenOCD (C, more mature/broad support) vs. STM32CubeProgrammer CLI (official ST tool, less flexible for custom checks). Recommend pyOCD for v1 given scripting flexibility — needs your sign-off.
2. **Language/stack for the application itself**: Python is a natural fit given pyOCD is Python-native and this is a bench/engineering tool, not something needing high performance. Confirm, or state a preferred language.
3. **GPIO functional test wiring**: Verifying GPIO output/input behavior needs either a loopback wire, a logic analyzer, or a second GPIO read-back path. Please confirm what bench equipment is available beyond the ST-Link V2.
4. **Datasheet revision pinning**: STM32F103C8T6 datasheet/reference manual have had multiple revisions. Which revision(s) should be the source of truth?
5. **Report distribution**: Do reports need to go anywhere (shared drive, dashboard, ticketing system) or is a local file sufficient for v1?
6. **Multiple chip samples**: Even though v1 is single-unit, should the tool track results across multiple chip samples/serial numbers over time (e.g., for detecting batch variance), or is that out of scope entirely?

---

## 9. Milestones (Proposed)

| Phase | Deliverable | Notes |
|---|---|---|
| M0 | Bench setup validated | ST-Link V2 + STM32F103C8T6 connects via chosen debug stack (manual test) |
| M1 | Transport layer | Read/write memory & registers over SWD, wrapped in app's own API |
| M2 | Datasheet model v1 | Structured data for identification, memory map, RCC reset values |
| M3 | Check engine v1 | Runs checks from datasheet model, produces PASS/FAIL/INDETERMINATE results |
| M4 | Reporting v1 | Human-readable + JSON report generation |
| M5 | GPIO functional check | Pending bench equipment decision (Section 8, item 3) |
| M6 | v1 release | Full check suite (Section 5.3) running end-to-end, documented |

---

## 10. Success Metrics

- The application correctly identifies a genuine STM32F103C8T6 (device ID/revision ID check passes).
- The application correctly flags a mismatch when pointed at a *different* STM32F1-family part (e.g., a different memory density variant), demonstrating real discriminating power, not just a rubber-stamp pass.
- All v1 checks in Section 5.3 are traceable to a specific datasheet/reference-manual citation.
- A new check can be added by editing the datasheet model data file alone, with no application code changes.

---

## 11. Risks

| Risk | Impact | Mitigation |
|---|---|---|
| Reference manual ambiguity (register behavior not fully/clearly documented) | Some checks may be INDETERMINATE rather than PASS/FAIL | Explicitly support an INDETERMINATE status rather than forcing binary results |
| Debug stack (pyOCD/OpenOCD) quirks specific to STM32F1 | Delays in M1 | Time-box a spike early to validate basic read/write before building the check engine on top |
| Scope creep into electrical/analog testing | Timeline slip | Keep v1 explicitly digital/functional only; revisit analog scope after v1 |
| Accidental bricking via flash/option byte writes | Damaged test hardware | Default to read-only operations; require explicit confirmation for any write that isn't reversible |

---

## Next Steps
Please review Sections 3 and 8 in particular — those are the assumptions and open decisions that most affect scope and timeline. Once confirmed, this PRD can be finalized and used to scope M0/M1 work.
