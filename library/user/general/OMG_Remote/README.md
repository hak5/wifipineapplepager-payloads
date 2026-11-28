
# OMG_Remote
#### Author: 0i41E
#### Created on Pager Firmware: 2.1.0
#### Requirements: O.MG Elite Device, Fireware Version v4.0-261109 min.
#### Version: 1.0

**OMG_Remote** is a proof on conecept to interact with your OMG device over web sockets. It enables you to execute payloads which you have saved in the first three slots or to use self destruct.

## Preperation
#### Setup
- Your first step is to create a payload on your OMG device and save it. (The first three payload slots can be executed via this payload)
<img width="751" height="502" alt="omg_save" src="https://github.com/user-attachments/assets/6c388363-d8ab-4911-b7b5-09383320504f" />

- When this is done, execute the `OMG_Remote` payload on your pager and navigate to `Setup`. This requires internet connectivity. It'll update and install the required python3 dependencies. That's it.
- To prevent users from using `Self Destruct` by accident, this feature was disabled by default. Implement the web socket call yourself, based on the documentation: https://github.com/O-MG/O.MG-Firmware/wiki/WebSocket-API#cd-self-destruct - If not needed, leave it as it is.

#### Connect
- To connect, execute the `OMG_Remote` payload on your pager and navigate to `Connect`. Insert your OMG devices access point SSID and passphrase. When asked, press the button to verify a working web socket connection via `SVStatus`
<img width="1323" height="939" alt="omg_svstatus" src="https://github.com/user-attachments/assets/d2ce5982-cc7a-4f88-af36-c95b6f924426" />


## Execution
You can select between the first three payload slots when executing the payload. Via `PLRead` the payload will be displayed before proceeding. Verify that you want to run the payload by pressing the **DOWN** button. To abort, press **B**(Red).
When **DOWN** gets pressen, the payload is executed via `PLRun`.
<img width="1315" height="948" alt="omg_execute" src="https://github.com/user-attachments/assets/1ba8ed3a-1534-473c-9566-8e5091a47cac" />


## Troubleshooting
- Network unreachable when trying to check web socket connection or during payload execution? Check your WiFi connection.
  <img width="775" height="352" alt="omg_svserror" src="https://github.com/user-attachments/assets/08ebee81-7124-4c18-b520-da836bf8aa43" />
- Error during payload execution? Your payload slot may be empty.

   <img width="480" height="222" alt="pager-20261128-185721" src="https://github.com/user-attachments/assets/2e401772-0a92-4b0d-9c40-48a6605235f2" />
  
