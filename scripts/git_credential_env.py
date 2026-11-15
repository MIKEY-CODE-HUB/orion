#!/usr/bin/env python3
import os, sys
if len(sys.argv) > 1 and sys.argv[1] == "get":
    print("username=x-access-token")
    print("password=" + os.environ.get("ORION_GIT_TOKEN", ""))
