# Pokemon Colosseum GOD Access

A screen reader mod for the PC ports of Pokémon Colosseum and Pokémon XD: Gale of Darkness that lets blind players play the whole story of both games with an Xbox controller. It works out which game you are playing by itself.

It reads the game out loud through your screen reader (NVDA, JAWS, Narrator, ZDSR, System Access and others) or, with none running, through a Windows voice. It tells you what is around you, leads you there with 3D sound or walks you there by itself, and describes the story scenes and every area of the story, through to the ending.

[Download the latest version](https://github.com/RetroSanity/Pokemon-Colosseum-GOD-Access/releases/latest)

## What it does

- Reads the game: dialogue page by page, menus and the help line under them, yes or no questions, naming screens, the bag with each item's description, the PC's boxes, the P★DA (Snag List, Strategy Memo and e-mail) and the summary screens.
- Battles: whose turn it is and their HP, each move's type, PP, power and accuracy and how well it works on each foe, the highlighted target, HP as it changes, level ups with every stat, and what your partner says.
- Nearby list: people, items, things to check and doors, each with the way to push the stick and how far. Doors are named by where they lead, people by their names or by how they look, and things to check by what they are, for the whole game.
- Auto walk: pick anything in the list and the mod walks you there, round walls, fences and people, up stairs and ramps, and through doors. At a person or a thing it turns you to face it.
- 3D beacon: if you'd rather walk yourself, follow a knock that plays where the next turn of the way is (use headphones). It leads you round obstacles and knocks faster as you get close.
- Audio descriptions: a sentence or two describing what happens on screen in the story scenes and movies, and a description of every area of the story when you hold both bumpers.
- Mod settings on the pause menu: audio descriptions, 3D sound and beep volume.
- Installs with one file and updates itself: it checks for a new version each time the game starts.

## Pokémon XD: Gale of Darkness

Everything above works in Pokémon XD too, and the story can be played through to the ending. On top of that:

- Auto walk solves the puzzles on the way to what you picked: it pushes the crates on the wrecked ship and in the Cipher Key Lair, pushes Citadark Isle's stone blocks into the lava to make stepping stones, rides the moving platforms, and takes the cranes on the fortress's fifth floor (going up and dropping through the floor panels when a platform can only be reached from above). It tells you what it is doing, and any button stops it.
- The Purify Chamber, the PC with your party beside the box, Poké Spots and their snacks, the Shadow Monitor and the P★DA are read.
- Audio descriptions of the story scenes and movies, from the opening to the ending, and descriptions of the story's main areas when you hold both bumpers.
- The mod says "XD PC Access ready" when the game has started.

## Requirements

- Windows 10 or 11, 64-bit
- The PC port of Pokémon Colosseum or of Pokémon XD: Gale of Darkness (or both), set up with the [Colosseum Launcher](https://github.com/chasem-dev/colosseum-launcher/releases/latest) (download it from its latest release; it builds the game from your own disc image, the USA version). The games are not included here.
- Python 3 (the installer offers to install it if it is missing)
- An Xbox controller, or the keyboard
- A screen reader is recommended; without one, a Windows voice is used
- The internet for installing Python and for the automatic updates

## Installing

1. Download the zip from the [latest release](https://github.com/RetroSanity/Pokemon-Colosseum-GOD-Access/releases/latest) and unzip it anywhere.
2. Run Install Colosseum GOD Access.bat. It checks for Python, puts the mod in its own folder, Colosseum PC Access, in your Documents, and asks whether the mod should start by itself whenever you play.
3. Start Pokémon Colosseum or Pokémon XD from the Colosseum Launcher. The mod says "Colosseum PC Access ready" or "XD PC Access ready" when the game has started. If you chose not to have it start by itself, run Start Colosseum PC Access.bat in the mod's folder each time you play Colosseum, or Start XD PC Access.bat in its xd folder for XD.

The first time, the mod asks you to close the game and start it again once, so that it can take over the D-pad while you hold the left bumper.

## Controls

Hold the left bumper and use:

| Button | What it does |
| --- | --- |
| D-pad left and right | Change group: people, items, things to check, doors and exits, battle spots |
| D-pad up and down | Next and previous thing in the group, nearest first |
| Left stick press | Auto walk to it (again to stop) |
| Right stick press | 3D beacon to it |
| B | Stop the beacon |

| Button | What it does |
| --- | --- |
| Both bumpers held | What the area you are in looks like |
| Left bumper and D-pad, in a battle | A Pokémon on the field, with its level, HP and type |

The mod's keyboard keys work too: press 0 in the game to hear them, or see README.txt in the download.

## Updating

The mod updates itself each time the game starts and says "Updated to version" when it has. Only the files that changed are downloaded, and your settings and what the mod has learned are kept. To update by hand, run Start Colosseum PC Access.bat, or run the installer again.

## Reporting a problem

Everything the mod says is written to coloaccess.log in the mod's folder (for Pokémon XD, to xdaccess.log in its xd folder). Please say what you were doing and where in the game you were, and attach the log, when you report a problem in [Issues](https://github.com/RetroSanity/Pokemon-Colosseum-GOD-Access/issues).

## Credits and licences

- Made by RetroSanity.
- The PC port of Pokémon Colosseum and the [Colosseum Launcher](https://github.com/chasem-dev/colosseum-launcher) are by chasem-dev, built from the [pkmn-colosseum](https://github.com/dougchansan/pkmn-colosseum) decompilation; the launcher sets up the PC port of Pokémon XD too. Without them there would be nothing to make accessible.
- [Prism](https://github.com/ethindp/prism) by ethindp for screen reader and Windows voice support (prism.dll, MPL 2.0)
- [Steam Audio](https://valvesoftware.github.io/steam-audio/) for the 3D sound (phonon.dll, Apache 2.0)
- [OpenAL Soft](https://openal-soft.org/) for the sound output (LGPL)
- NVDA Controller Client for speech through NVDA when Prism isn't available

Their licences are in the lib folder of the download.

Pokémon Colosseum and Pokémon XD: Gale of Darkness belong to Nintendo, Creatures, GAME FREAK and The Pokémon Company. This is a fan-made accessibility project. It contains no game code, graphics, sound or ISO; you need your own copy of the games. So that it can describe the game, the mod carries some information about it, such as the names of places and people and descriptions of scenes and areas.
