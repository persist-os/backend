import sys
import os

# Ensure the backend-new/app directory is on the Python path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../../app")))

from notion_integration.sync_to_library import main

if __name__ == "__main__":
    main()
