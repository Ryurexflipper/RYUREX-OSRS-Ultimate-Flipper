Ryurexflipper (Python edition)

What you need
- Windows, 64-bit.
- Python 3.12, 64-bit, from https://www.python.org/downloads/
- Internet at the first start. The packages are downloaded then, into the .venv folder here.
  Nothing else has to be installed. Node.js for the website is included, unless this folder was
  built with -NoWebsite.
- Docker Desktop only if you want to run the website in Docker.

How to start
Double-click Ryurexflipper.bat. The first start takes a few minutes and shows a window with
the progress. Later starts open the app directly.
Keep this folder in a short path, such as C:\Ryurexflipper, in a place you can write to.

Native or Docker
Press Local Dashboard in the app. Without Docker the services run on this PC and stop when you
close the app. If Docker Desktop is installed, you can choose Start with Docker instead.
A folder built with -NoWebsite can only use Docker for this.

Where your data is
In the folders data, config, cache and logs here. They are made at the first start.

Back up
Close Ryurexflipper, then copy data, config, cache and logs somewhere safe.
These files contain your keys, so do not share them.

Update
Close Ryurexflipper. Replace all program files and folders with the new ones, but keep data,
config, cache and logs. The next start installs new packages when needed.

If it does not start
Look in the logs folder. You can also delete the .venv folder; the next start makes it again.
