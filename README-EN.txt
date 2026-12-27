Hunt Agent 1.3.3  |  Windows 10 or 11, 64-bit
English quick start  |  Full guide with screenshots in README-EN.md
Para español, abre LEEME.txt o README.md.

OPEN ONLY HuntAgent.exe
-----------------------
The ZIP includes Python and Tesseract OCR. You do not need to install them.
Leave the tesseract folder next to HuntAgent.exe. The app runs OCR for you.

FIRST RUN
---------
1. Right-click the ZIP and choose Extract All. Use a folder you can write to.
   Keep the files together. Open the extracted folder before launching the app.

2. Start BlueStacks 5. For your first test, run only the instance you want.
   In Settings > Display, choose Landscape, 1920 x 1080 and 240 DPI.
   In Settings > Advanced, enable Android Debug Bridge (ADB).
   See assets\Display_resolution.png and assets\ADB_setting.png.
   Open Call of Spartan in English. Go to the world map and close pop-ups.

3. Double-click HuntAgent.exe. The panel opens in Spanish the first time.
   At the top right, open Idioma and choose English. The app remembers it.

4. To test the connection without sending troops, click Connect BlueStacks.
   Check that the port matches your instance. If you want to check the game
   image too, click Limits and tools > Screenshot. The PNG in
   capturas_caza\manual\ should be 1080 pixels wide by 1920 pixels high.

5. For a live test with at most one march, use these settings.
   Hunt > Daily goal             0
   Hunt > RTP limit              0  (no random teleports)
   Limits and tools > Marches    1

   Check your level and troops. A live test may spend spears and use War
   spear items from inventory. Click Start hunt when ready. Hunt Agent
   connects to ADB and checks Tesseract and the image templates for you.
   If there is no suitable target, the session may end without a march.

6. Stay with the game. Use Stop safely to finish early. If the app asks
   for help, check the game and use Continue or Return to map.

IF SOMETHING GOES WRONG
-----------------------
ADB disconnected? Check that BlueStacks is open, ADB is on and this file
exists at the expected location.
C:\Program Files\BlueStacks_nxt\HD-Adb.exe

OCR failed? Extract the full ZIP again. Keep the entire tesseract folder
beside HuntAgent.exe. You do not need to launch tesseract.exe yourself.

For help with the radar, profiles, spear estimates, screenshots and updates,
see README-EN.md. Review the game rules before using automation.

LOCAL DATA AND UPDATES
----------------------
Clear records deletes hunt history for every profile in the same folder.
To update, close the app and extract the whole new ZIP into that folder.
Share the original ZIP. Your working folder may contain private screenshots,
logs, profiles and hunt records.

Third-party notices are in tesseract\licenses\NOTICE.txt.
This software is based in part on the work of the Independent JPEG Group.
