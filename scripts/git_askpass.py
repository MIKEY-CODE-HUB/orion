#!/usr/bin/env python3
import os
import sys

prompt = sys.argv[1] if len(sys.argv) > 1 else ""
if "username" in prompt.lower():
    print("x-access-token")
else:
    print(os.environ.get("ORION_GIT_TOKEN", ""))
