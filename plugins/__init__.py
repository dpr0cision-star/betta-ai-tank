"""
plugins/
--------
Every .py file in this folder is imported automatically at startup.
Any function decorated with @register_tool becomes a tool the AI fish can use.

Files starting with an underscore (e.g. _work_in_progress.py) are skipped.
See README.md -> "Writing your own plugin".
"""
