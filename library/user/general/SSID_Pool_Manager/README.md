# SSID Pool Manager
This payload is intended to manage multiple separate SSID pools and easily switch between them. By default the files containing the pools are stored in `/root/loot/pools` directory (which the payload creates automatically if needed).

## Features

- Save the current pool to file (will prompt for the filename). If the file already exists, gives option to either override the file with the new pool or append the current pool to the end of the file. 
- Append to the current pool from a file
- Overrides the current pool from a file (shortcut for clearing the pool and then adding from file)