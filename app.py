#!/usr/bin/env python3
"""
HuggingFace Spaces entry point.

Gradio expects 'app.py' at the root by default.
Simply re-exports from gradio_app.
"""

from gradio_app import main

if __name__ == "__main__":
    main()
