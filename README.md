# Free Fire Bot Fleet (emulator + ADB)

Emulator instance guli te ADB diye screenshot niye button chine tap kore.
Game er internal data, offset ba network protocol lage na.

## Kivabe kaaj kore
1. PC te LDPlayer, MEmu ba BlueStacks er onek instance chalu thake, protita te ADB on.
2. `adb devices` e jei instance guli "device" dekhay, script protita er jonno alada worker thread chalay.
3. Worker bar bar screenshot nay (`adb exec-out screencap -p`) ar `templates/` er chhobi er sathe match kore (OpenCV template matching).
4. Match hole `adb shell input tap x y` diye oi jaygay tap kore.
5. Ekta instance fail korle baki guli cholte thake.

## Duto script
- `bot_fleet.py`: config er step onujayi ekta ekta kore button tap kore (jemon login, lobby).
- `squad_join_bot.py`: chat e "join" button dekhle tap kore, squad e dhukeche kina verify kore, na hole cooldown er por abar chesta kore.

## Setup
    pip install -r requirements.txt
    adb devices
    adb shell pm list packages | findstr /i fire    # package name ber korte

1. `templates/` e nijer screenshot theke button er chhobi crop kore rakhun.
2. Sob template ekoi resolution ar DPI er instance theke nite hobe.
3. `config.json` ba `squad_config.json` e package name, template name ar chat er jayga din.

## Chalano
    python bot_fleet.py config.json 1
    python squad_join_bot.py squad_config.json 1

Prothome 1 ta instance diye test korun, tarpor sonkha barben.

## Sotorkota
- Eta compile ba test kora hoy nai, apnake nijer instance e verify korte hobe.
- Match threshold (0.85) ekta andaj, tune korun.
- Password, token ba account tothyo kokhono repo te commit korben na.
