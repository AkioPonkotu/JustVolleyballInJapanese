"""Headless entry point; packaged independently from the installer and translation."""
import sys
from auto_update import cli

if __name__ == '__main__':
    sys.exit(cli())
