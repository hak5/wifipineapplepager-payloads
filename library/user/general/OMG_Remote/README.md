
# OMG_Remote
#### Author: 0i41E
#### Created on Pager Firmware: 2.1.0
#### Requirements: O.MG Elite Device, Fireware Version v4.0-261109 min.
#### Version: 1.0

**OMG_Remote** is a proof on conecept to interact with your OMG device over web sockets. It enables you to execute payloads which you have saved in the first three slots or to use self destruct.

## Preperation
#### Setup
- Your first step is to create a payload on your OMG device and save it. (The first three payload slots can be executed via this payload)
- When this is done, execute the `OMG_Remote` payload on your pager and navigate to `Setup`. This requires internet connectivity. It'll update and install the required python3 dependencies. That's it.
- To prevent users from using `Self Destruct` by accident, this feature was disabled by default. Implement the web socket call yourself, based on the documentation: https://github.com/O-MG/O.MG-Firmware/wiki/WebSocket-API#cd-self-destruct - If not needed, leave it as it is.

#### Connect
- To connect, execute the `OMG_Remote` payload on your pager and navigate to `Connect`. Insert your OMG devices access point SSID and passphrase. When asked, press the button to verify a working web socket connection via `SVStatus`

## Execution
You can select between the first three payload slots when executing the payload. Via `PLRead` the payload will be displayed before proceeding. Verify that you want to run the payload by pressing the **DOWN** button. To abort, press **B**(Red).
When **DOWN** gets pressen, the payload is executed via `PLRun`.

## Troubleshooting
