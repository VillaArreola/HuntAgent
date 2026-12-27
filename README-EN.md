# Hunt Agent

[Español](README.md) · [English quick start](README-EN.txt)

**v1.3.3 · Windows 10 or 11, 64-bit · BlueStacks 5**

Hunt Agent automates level 1–6 monster hunts in **Call of Spartan** on a local BlueStacks instance. You can set a daily goal, filter targets by distance and troop type, limit random teleports, save profiles and track estimated spear use.

**Open only `HuntAgent.exe`.** The Windows ZIP includes Python, Tesseract OCR, the English recognition model and 32 image templates. Leave the `tesseract` folder next to the app. You do not need to install or run anything inside it.

## First run

1. Right-click `HuntAgent-v1.3.3-Windows.zip`, select **Extract All** and choose a folder you can write to, such as a folder under Documents. Keep the extracted files together.
2. Open BlueStacks 5 and follow the [visual setup guide](#bluestacks-visual-setup). For your first test, run only the instance you want to use. Open Call of Spartan in English, go to the world map and close any pop-ups.
3. Double-click **HuntAgent.exe** in the extracted folder. The panel opens in Spanish on first launch. In the top-right **Idioma** menu, select **English**. The app remembers your choice.
4. To check the connection without hunting, click **Connect BlueStacks** and verify the port. This step is optional. Opening the panel does not send troops.
5. When you are ready for a live test, use the settings below. Check the monster level and your troops before clicking **Start hunt**. Hunt Agent connects to ADB and checks the bundled OCR engine and templates automatically.

**Stay with the game during a hunt.** Starting a hunt can spend spears and use War spear items from your inventory. Review the game rules before using automation. Avoid running two controllers against the same instance.

### Try at most one march

| Tab | Setting | Value |
| --- | --- | --- |
| Hunt | Daily goal | **0** so the march limit applies |
| Hunt | RTP limit | **0** to prevent random teleports |
| Limits and tools | Marches | **1** |

![Limits and tools with Marches set to 1, no daily goal and the hunt stopped](docs/limits-en.png)

If no suitable target is available, the test may end without a march. Use **Stop safely** to finish early. If the agent requests help, check the game and choose **Continue** or **Return to map**. If the hunt stops completely, resolve the problem before starting again.

## BlueStacks visual setup

Open **Settings** in the instance you plan to use. The screenshots below show the reference machine.

### 1. Display

Under **Display**, select **Landscape**, **1920 × 1080** and **240 DPI (Medium)**. The reference machine uses the BlueStacks cursor and **100%** interface scaling. Save the changes and restart BlueStacks if prompted.

![Display showing Landscape, 1920 × 1080, 240 DPI and 100% scaling](assets/Display_resolution.png)

### 2. Phone

The reference machine uses **Phone → Choose a predefined profile → Samsung Galaxy S22** and **Network provider → TMOBILE**. BlueStacks warns that changing the profile deletes Android framework data. Keep your existing profile if the instance already works.

![Phone settings showing the Samsung Galaxy S22 profile and TMOBILE](assets/Phone_setting.png)

### 3. ADB connection

Under **Advanced**, enable **Android Debug Bridge (ADB)**. The example shows **127.0.0.1:5555**. The two **Input debugging** switches in the screenshot display taps and pointer positions. Keep ADB accessible only from your computer.

![Advanced settings showing local ADB on port 5555 and both input debugging switches enabled](assets/ADB_setting.png)

Hunt Agent looks for `C:\Program Files\BlueStacks_nxt\HD-Adb.exe` and tries port **5555** first. If that port is unavailable, it checks the local ports listed in `C:\ProgramData\BlueStacks_nxt\bluestacks.conf`. If several alternatives respond, select the port shown in your instance. The agent stays on the same instance during the hunt. From the command line, you can specify a port with `--adb-port 5565`.

**Check the game orientation.** With the agent stopped and the game on the world map, click **Limits and tools → Screenshot**. Check the PNG in `capturas_caza/manual/`. The BlueStacks base display is landscape, but the captured game image must be **1080 pixels wide by 1920 pixels high**.

## Session settings

![Hunt Agent in English with an 18 km limit and a daily goal of 100](docs/hunt-agent-en.png)

*This example uses a daily goal of 100. Use 0 for the one-march test.*

- **Language** switches between English and Español immediately. It changes the panel language without changing the game or OCR language.
- **Distance** offers No filter, 10 km, 15 km, 18 km and 20 km. The limit is inclusive. At 15 km, a target at 15 km passes and one at 16 km is rejected. If OCR cannot read the distance, Hunt Agent assumes the target is nearby.
- **Level** controls the radar. If the selected level already matches, the agent leaves the slider alone. Otherwise it taps the level and checks the result. It can make one corrective tap. If the level remains unconfirmed, it stops before searching.
- **Fast** speeds up taps and screen recognition. Travel time depends on the game. Try **Classic** if your emulator changes screens slowly.
- **Daily goal** counts estimated kills at the selected level. A positive goal overrides both the march and search limits. Set it to 0 to apply both limits. The counter uses the local calendar day and is shared by profiles in the same folder.
- **RTP limit** caps random teleports per session, even with a daily goal. With a positive goal, **Auto** allows up to the goal multiplied by hits per kill. Enter **0** to prevent teleports.
- **Hits / kill** and **Spears / hit** drive the estimates. Each confirmed march adds the configured spear cost. Adjust the hit count if your damage changes.
- **Budget** multiplies the goal by hits per kill and spears per hit. **Remaining** accounts for today's kills at the selected level and compatible partial hits. With a goal of 0, the budget uses the march limit. A spear cost of 0 disables the estimate. Inventory is not deducted.
- **Active time** includes troop travel. It pauses for manual intervention, freezes at the end of the session and resets when you start a new hunt. Average time and estimated time remaining appear after the second estimated kill.

Both budget rows show the exact number of 50,000-spear stacks. For example, **27.8 stacks** means 27 full stacks plus 40,000 spears. At 3 hits per kill and 5,194 spears per hit, 100 level 5 kills require **1,558,200 spears (31.164 stacks)**. After 40 kills, **934,920 spears (18.6984 stacks)** remain.

| Example | Hits per kill | Spears per hit | Estimated spears per kill |
| --- | ---: | ---: | ---: |
| Level 3 | 1 | 2,190 | 2,190 |
| Level 5 | 2 | 5,194 | 10,388 |
| Level 5 | 3 | 5,194 | 15,582 |

[View a simulated session in the Spanish panel](docs/hunt-agent.png).

## Navigation options

The **Hunt** tab has four independent options in both Fast and Classic modes. All are off by default. Version 1.2 profiles with variation enabled turn on the first two. Moving the world map requires explicit selection. Use **Save** to keep your profile and **Restart** to apply changes during a session.

The options share a random interval of **3 to 10 confirmed marches**. At each interval, the agent picks one enabled option and draws a new interval. For example, intervals of 3, 5 and 10 lead to selections after marches 3, 8 and 18. Failed searches, teleports and previous sessions do not count.

| Option | When selected | Effect |
| --- | --- | --- |
| Vary taps (`--randomize-actions`) | Next search | Moves one tap on the magnifying glass, Search button or monster card by up to 3 pixels per axis. |
| Pause at formation (`--vary-formation`) | Next attack attempt | Adds 0–80 ms before checking team selection. |
| Visit city during march (`--visit-city`) | While waiting for that march | Enters and leaves the city without moving the interior view. |
| Pan world map (`--pan-map`) | While waiting for that march | Moves the world map 80 pixels left or right. |

If the required screen is unavailable, the agent skips the option without replacing or queuing it. Visiting the city or moving the map requires an active march and a visible **Go Home** button. Radar and spending confirmation taps remain fixed. The agent still checks twice for a free queue and handles stalled marches separately.

After recognizing **Kingdom**, the city visit adds 0–80 ms before tapping the exit. Loading and visual checks take additional time. If a recognized offer appears, the agent taps outside it and checks the screen before retrying. It asks for help if it cannot confirm the return. If troops arrive during the visit, the next search may start later.

## Screenshots, privacy and updates

To reset progress, stop the hunt and click **Clear records** beside **Restart**. Confirming deletes the entire hunt history in that folder, including daily progress across profiles. It preserves the profiles, screenshots and error history.

In **Limits and tools**, check storage usage, disable **Automatic screenshots** or click **Clear screenshots**. On startup and after each save, the agent keeps the latest 10 error screenshots and 20 debug screenshots. Use `--debug` for debug captures. Cleanup preserves manual screenshots and error text.

| Local files beside the app | Contents |
| --- | --- |
| `perfiles_caza.json` and `preferencias.json` | Profiles, language and screenshot preferences |
| `registro_caza.csv` and `registro_errores.csv` | Hunt statistics and error history |
| `capturas_caza/manual/` | Images saved with Screenshot |
| `logs/` | Up to three 5 MiB log files, including the active file |

To update, close Hunt Agent and extract the entire new ZIP into the same folder. To move to a new folder, copy the JSON and CSV files you want to keep. Save manual screenshots separately if needed. Share the original distribution ZIP. Your working folder may contain screenshots and logs that identify your account.

## Troubleshooting

**ADB disconnected?** Check that BlueStacks is running, that ADB is enabled and that `C:\Program Files\BlueStacks_nxt\HD-Adb.exe` exists. Hunt Agent uses that fixed path. Click **Connect BlueStacks** and compare the port with **Advanced** in the instance you intend to use.

**OCR check failed?** Extract the complete ZIP again. Check that `tesseract\tesseract.exe` and `tesseract\tessdata\eng.traineddata` are present beside the app in their original folders. Hunt Agent starts the bundled engine automatically. If it is missing or fails, the app also checks for an existing installation at `C:\Program Files\Tesseract-OCR\tesseract.exe` with its English model.

**Radar not recognized?** Check the captured game resolution, close pop-ups and return to the world map. Stop the hunt before taking a manual screenshot. Open **View errors** to review recent failures.

**Why does an error say “Removed”?** Automatic cleanup removed the image. The error text is still available.

## Development and packaging

Skip this section if you are using the Windows ZIP. These commands are for developers working from source with 64-bit Python 3.14 and PowerShell on Windows.

From the project root, create the environment and run the checks.

```powershell
py -3.14 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m unittest discover -s tests -p "test_hunt*.py"
.\.venv\Scripts\python.exe hunt_agent.py --check-assets
```

With BlueStacks running, test recognition and benchmark captures without sending taps.

```powershell
.\.venv\Scripts\python.exe hunt_agent.py --dry-run --fast --no-captures
.\.venv\Scripts\python.exe hunt_agent.py --benchmark-captures 5
```

Launch the panel from source with `.\.venv\Scripts\pythonw.exe Iniciar_Caza.pyw`. To build a distribution, update `VERSION` in `hunt_config.py` when appropriate, close HuntAgent.exe and run the build script.

```powershell
.\build_hunt_exe.ps1
```

The build uses UB Mannheim Tesseract x64 5.5.0.20241111 from `C:\Program Files\Tesseract-OCR`. Pass `-TesseractDir` to select another source directory. The script checks file hashes against `assets/ocr-windows.json`. When changing OCR versions, review the DLLs, English model, hashes and third-party notices.

The script runs tests, checks templates, builds the executable with PyInstaller and validates the ZIP and SHA-256 checksum in a temporary directory. It checks portable OCR, a clean extraction and an upgrade with test data. Third-party notices are in `tesseract/licenses/NOTICE.txt`.
