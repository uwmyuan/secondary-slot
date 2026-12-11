"""Minimal matplotlib stub so ppo_report.save_all_reports can be imported on a
box without matplotlib installed. The plotting block in save_all_reports is
guarded by `if len(cr) > 0 or len(tr) > 0`; our verification runs with an empty
history, so no plotting actually executes — we only need the import to succeed.
"""
