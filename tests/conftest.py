def pytest_terminal_summary(terminalreporter, exitstatus, config):
    report = getattr(config, "_ddi_gold_report", None)
    if report:
        terminalreporter.section("D1 gold list")
        terminalreporter.write_line(report)
    d2 = getattr(config, "_ddi_d2_mini", None)
    if d2:
        terminalreporter.section("D2 mini ingest")
        terminalreporter.write_line(d2)
    d4 = getattr(config, "_ddi_d4_coverage", None)
    if d4:
        terminalreporter.section("D4 coverage")
        terminalreporter.write_line(d4)
    d3 = getattr(config, "_ddi_d3_labels", None)
    if d3:
        terminalreporter.section("D3 label support (distinct drugs per CYP)")
        terminalreporter.write_line(d3)
    e1 = getattr(config, "_ddi_e1_counts", None)
    if e1:
        terminalreporter.section("E1 splits")
        terminalreporter.write_line(e1)
    for attr, title in (("_ddi_e2_match", "E2 degree matching"),
                        ("_ddi_e2_prevalence", "E2 realised prevalence")):
        v = getattr(config, attr, None)
        if v:
            terminalreporter.section(title)
            terminalreporter.write_line(v)
