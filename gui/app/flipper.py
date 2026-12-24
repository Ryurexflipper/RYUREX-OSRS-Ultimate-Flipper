import sys, subprocess, os
if __name__ == '__main__':
    sys.exit(subprocess.call([sys.executable, os.path.join(os.path.dirname(__file__), 'frontend', 'flipper.py')] + sys.argv[1:]))
