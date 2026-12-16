Colosseum PC Access
A screen reader companion for the native PC ports of Pokemon Colosseum and
Pokemon XD: Gale of Darkness (the ones the Orre / Colosseum Launcher sets
up). Built from Colosseum Access, the Dolphin version. It works out which of
the two games you are playing by itself; for XD it calls itself XD PC
Access (see "Pokemon XD" below).

What it does
It runs next to the game, reads the game's memory and speaks through your
screen reader (NVDA, JAWS, Narrator, ZDSR, System Access and others) using
Prism. If no screen reader is running it uses a Windows voice.

Installing
You need the PC port of Pokemon Colosseum, set up with the Colosseum
Launcher (download it from
https://github.com/chasem-dev/colosseum-launcher/releases/latest; it builds
the game from your own disc image of Pokemon Colosseum, USA version),
and Python 3 (the installer offers to install Python if it is
missing). Unzip the download anywhere and run "Install Colosseum GOD
Access.bat". It puts the mod in Colosseum PC Access in your Documents folder
and asks whether the mod should start by itself whenever you play. Run it
again at any time; your settings and what the mod has learned are kept.

Starting it
If you chose to have it start by itself: whenever Pokemon Colosseum is
running, the mod runs too, with no window of its own, and it stops when you
close the game. It says "Colosseum PC Access ready" when the game has
started. This is done by a small helper that starts with Windows
("Colosseum PC Access (auto start)" in your Startup folder). To stop it
starting with Windows, delete that file from the Startup folder.
Otherwise, or whenever you like, run "Start Colosseum PC Access.bat"; that
copy takes over until you close it. Starting the mod again always closes
the copy and the window that were running before.

Updates
The mod updates itself from its GitHub page, Pokemon Colosseum GOD Access:
it checks each time the game starts (and each time you run "Start Colosseum
PC Access.bat") and downloads only the files that changed. When it has
updated, it says "Updated to version" and the version after "ready". Your
settings, logs and what the mod has learned are never replaced. To stop it
updating, put a file called no_updates.txt in the mod's folder.

Pokemon XD
The mod works the same way in Pokemon XD: Gale of Darkness, with the same
keys and buttons, and the story can be played through to the ending. The mod says "XD PC Access ready"
when XD has started. Its settings, log (xdaccess.log), pictures and what it
learns are kept in the xd folder inside this one, with its names and
descriptions in xd\xddata. It starts by itself with XD the same way as with
Colosseum; to start it by hand, run "Start XD PC Access.bat" in the xd
folder.

In XD, auto walk also solves the puzzles on the way to what you picked: it
pushes the crates on the wrecked ship and in the Cipher Key Lair, pushes
Citadark Isle's white stone blocks into the lava to make stepping stones,
rides the moving platforms on the fortress's fourth floor, and takes the
cranes on the fifth floor, going up to the sixth floor and dropping through
its light blue panels when a platform can only be reached from above. It
says what it is doing; any button stops it.

The Purify Chamber, the PC with your party beside the box, Poke Spots and
their snacks, the Shadow Monitor and the P*DA are read, and the story scenes
and movies are described from the opening to the ending.

What it reads by itself
- Dialogue boxes, one page at a time, as each page appears.
- Battle messages, with the Pokemon's names filled in.
- The highlighted entry in menus: title menu, Yes and No boxes, name choice,
  pause menu, party screen, battle commands and moves.
- In the party screen, each Pokemon's name, level and HP.
- When choosing a move: its name, type, PP left, power and accuracy, then
  which foes it is super effective, not very effective or no use against
  (only where it isn't normal). Shadow Rush is super effective on any
  Pokemon that isn't a Shadow Pokemon.
- The battle box: whose turn it is and their HP (for example "ZAPDOS, 94 of
  94 HP: FIGHT, top left"), said straight away (the four are in a square: FIGHT
  and Items on top, Pokemon and Call below), with Pokemon (to switch) and
  Call (to snap yours out of Hyper Mode or wake it) in full words. When a
  move needs a target, the highlighted Pokemon with its HP and how well the
  move hits it, also said straight away. Two foes with the same name are
  told apart as "one" and "two".
- The party screen (in battle and from the pause menu): each Pokemon, with
  "In battle" for the ones out fighting, and Exit at the end. In battle,
  SHIFT says "send it into battle".
- The summary screen, page by page with left and right: Info (type,
  ability, HP and stats, heart gauge, nature, held item), Moves (each with
  type, PP, power and accuracy) and Ribbons.
- What your partner says in battle (such as when a Shadow Pokemon
  appears) is read in full: the battle lines after it wait their turn.
- The help line shown under many menus, and the description of the
  highlighted item in your bag, with the item's name.
- New text that appears on screen, such as headings. If a lot appears at
  once it reads the first few and tells you to press T for the rest.
- In battle, any Pokemon's HP after it changes (yours when they get hit as
  well as the foe's), and when one faints.
- When one of your Pokemon grows a level, how much each stat went up and
  what it is now.
- The name of the area when you move to a new one (not when a battle
  starts or ends, or when you come back from a menu or the naming screen).
- Things to check have names for the whole game, worked out from what the
  game says about each one (for example "bookshelf, books on Pokemon",
  "vending machine, out of order", "town map", "jail cell", "healing
  machine", "PC", "TV"). Anything still shown as "object" is named the first
  time you check it, from what the game says about it.
- On the world map, the name and description of the highlighted place as
  you move between places. Press A to travel there.
- Typing a new name: the letter under the cursor as you move, each
  letter you type or delete with the name so far, and when you switch
  between capital and small letters. Past the right-hand column are the
  small or capital letters, back and done buttons.

Keys
These only work while the game window is the active window. The PC port
uses some keys as game buttons (Space, X, C, Shift, V, F, Z, Q, E, Enter,
1 to 4, W A S D, the arrows, I J K L, G, Tab, Ctrl), so the mod's keys
are ones the game does not use.
- R: repeat the last dialogue page.
- T: read all the text on screen (see "Not done yet" below).
- B: in a battle, every Pokemon on the field with its HP.
- P: your party.
- F1 to F6: full details of that party Pokemon, including moves and PP.
- M: money and Poke Coupons.
- N: where you are and which way you are facing.
- H: the next thing in this area, nearest first, and which way to push
  the stick to reach it, for example "door to shop, 6 steps up and left".
  It lists exits, doors (named by where they lead), people, things you
  can check with A (such as TVs and objects with a message), and items
  and item boxes you have not picked up yet.
- O: the previous one.
- Y: start the beeps leading you to the one you picked (as LB and the right
  stick pressed in do on the controller).
- U: auto walk to the one you picked (as LB and the left stick pressed in).
- 9: audio descriptions on or off (see below).
- 8: taking pictures of scenes for new descriptions on or off (see below).
- 0: list these keys.

The controller list
Hold the left bumper to hear the list of things nearby. Keep holding it:
- D-pad left and right: change group. The groups are People, Items,
  Things to check, Doors and exits, and Battle spots. It says the group,
  how many, and the nearest one. Battle spots are places you stand on to
  start a battle, such as the battle area in the Pre Gym; most battles
  start by talking to a trainer instead (they are in People).
- D-pad up and down: the next or previous one in the group, nearest first.
- Press the right stick in: start the beeps leading you to the one you
  are on. Nothing beeps until you do this.
- Press the left stick in: auto walk takes you to the one you are on (see
  Auto walk below). Again to stop it.
- B: stop the beeping.
Hold both bumpers (left and right) together to hear what the area you are
in looks like. This is the only time the area's description is read: arriving
somewhere just says its name. Areas Claude hasn't described yet say so. As you
explore a new area, the mod saves up to four pictures of it from different
spots (with "Pictures for new descriptions" on), so Claude can write its
description when you ask. Most areas of the story are described, from
Outskirt Stand to the top of Realgam Tower. Note: the PC port also uses both
bumpers together to fast-forward the game, so the game speeds up while you
hold them.
While you hold the left bumper, the D-pad belongs to the mod alone, so it
doesn't walk you about or move a battle menu. To do this the mod adds a few
lines to the game's bindings.txt (in the launcher's game folder) that take
the D-pad away from the game, and passes your D-pad presses on to the game
itself (as the keys F13 to F16) whenever the left bumper isn't held. The
first time, it asks you to close the game and start it again once. Note:
the controller's D-pad then only works in the game while the mod is
running (the stick and the keys 1 to 4 always work). To undo it, delete the
lines between "Colosseum PC Access (begin)" and "(end)" in bindings.txt.
Once you press the right stick in, a knock leads you there, as in
Resident Access (use headphones). The knock plays where the next turn of
the way is, from the way you are facing: in front of you, behind you, or to
either side. Turn until it is straight ahead, when a second, higher knock
plays with it, and walk. It knocks faster as you get near, and two quick
notes play at each turn of the way. The way you face is taken from the way
you last walked, so walk a step or two and the knock settles where it
should be.
The way goes round walls, fences and people, and past other doorways
rather than through them, keeping well clear of walls where there is room.
If you walk into something the game's walls don't show (a statue, a crate,
the rim of a fountain), the mod remembers it for that area and works out a
new way round it straight away. The knocks stop while you hold the left
bumper. When you get there you hear two quick high notes and it says "At"
and the name. For a door or a way out, the knock takes you to the front of
it and then straight into the doorway itself. In narrow corridors the way
squeezes closer to the walls rather than giving up.
The knock uses OpenAL Soft (lib\openal_soft.dll, LGPL licence in
lib\OpenAL-COPYING.txt). With 3D beeps off in Mod settings (or the 7 key)
you get plain beeps instead: from the left or right speaker for which side
the way is, higher when it is ahead and lower when it is behind.

Auto walk
Hold the left bumper, pick something in the list and press the left stick
in: you walk there by yourself, the same way the knock leads, round walls,
fences and people and past other doorways (never through the top of a
staircase or another door). The knock plays as you go so you can hear
where you're heading. At a person, a thing to check or an item it stops
close by, turns you to face it and says "Here. Press A". At a door it
walks you up to it or through it. Touch the controller (push the stick or
press any button) to stop it, or press the left stick in with the left
bumper again. It stops by itself when someone talks to you or a scene
starts. If something is in the way that the game's walls don't show, it
steps round it, remembers it, and finds another way; if it really can't
get there it says so. It walks by holding the game's keyboard walking keys
(W, A, S and D), only while the game window is in front.

Someone behind a counter (like the nurse) can't be walked right up to: it
stops at the counter, faces them and says "Here, across the counter".
Things up on a roof or walkway that can't be reached from where you are
(or down below a drop) say "on a higher level" or "on a lower level" in the
list; auto walk won't try those, so look for stairs or a door that leads
there. Things you can walk to but that are well above or below the floor you
are on (a door at the foot of the terrace you stand on, say) say "up above"
or "down below"; auto walk follows the ramps and steps round to them, and
keeps to the floor (it won't walk off a terrace or try to go under one). When the game says a door is locked, the mod remembers it: the list
says "locked" after it and the way round keeps clear of it.

The bag
Items on the pause menu opens the bag. When it opens, and when you change
pocket with left and right, you hear the pocket's name and how many things
are in it. Up and down say the highlighted thing, how many you have and
where it is in the list (such as "POTION, 5 held, 2 of 9"), then what it
does. TMs say their number and move ("TM41, Torment"). Cancel at the end of
each list closes the bag.

The PC
Pokémon Storage: each box has 30 places in 5 rows of 6. Moving over one says
the Pokémon there (name, level, HP, Shadow and its heart gauge) and its row
and column, or "Empty". Above the box is the box's name, with how many
Pokémon are in it; left and right there change box, and the new box is
said. Above that is Party Pokémon, which shows your party beside the box
(each one, then Exit). Pressing A on a Pokémon says "Do what with ...?"
and then the choices (Move, Summary, Withdraw or Deposit, Mark, Release,
Cancel). Release asks "Release ...?" before Yes and No, and leaving the
box asks "Continue box operations?". Summary reads the Pokémon you picked.
Item Storage: Withdraw Items and Toss Items list what is stored (name, how
many, where it is in the list, then what it does), with Cancel at the end.
Deposit Items opens your bag as usual. Choosing how many says the number
as you change it, and which digit you are on.

The P★DA
Opening it says your Poké dollars and Poké Coupons. Snag List: each Shadow
Pokémon you have met, in order, with whether you snagged it (and if so,
whether it is still a Shadow Pokémon, ready to be purified, or purified),
and where it is in the list; A on one says it again. Strategy Memo: each
Pokémon met, with "caught" for ones you have and where it is in the list;
A shows its page, which says its types and abilities once you have caught
one (up and down go through them). E-mail: each e-mail's subject and
sender; A reads the e-mail, and up and down go to the others. Sort and
Alert Tone are at the bottom, and Alert Tone's list is read too.

Mod settings on the pause menu
The pause menu (Y in the field) has an extra row at the bottom: Mod
settings. Press down from Exit to reach it, or up from the top. The menu
wraps round: down from Mod settings goes back to the top. On Mod settings,
press right to open it. Then up and down choose a setting (round and
round), and left or right change it: audio descriptions, pictures for new
descriptions and 3D beeps (on or off), and beep volume (10 to 100 percent,
for the beeps that lead you and the notes when you arrive), Keyboard keys
and Controller buttons. Press B to leave. Don't press A there: the game's
own Exit is underneath, so A just closes the menu.

Changing the mod's keys and buttons
In Mod settings, press right on Keyboard keys or Controller buttons. Up and
down go through the mod's actions (repeat, party, money, where you are...),
saying each one's key or button; the first row, Back to mod settings, takes
you back with right. Everything goes round and round.
Keyboard keys: press right on an action, then press the new key. Keys the
game uses (Space, X, C, Shift, V, F, Z, Q, E, Enter, 1 to 4, WASD, the
arrows, IJKL, G, Tab, Ctrl and so on) can't be used, so the mod says so and
waits for another; Escape leaves it as it was. If another action had that
key, the two swap. Left on an action puts its first key back.
Controller buttons: left and right go through the buttons the mod can use
without getting in the game's way: LB with the right stick pushed a way,
LB with a trigger, LB with X, Y, Back or Start (the game hears those too),
the right stick on its own, or no button. A button another action has is
passed over. To start with: LB and right stick up repeats, down says where
you are, left your party, right reads the screen; LB and the left trigger
says everyone's HP in a battle, and LB and the right trigger the help.
The 0 key's help says the keys and buttons as you have set them.

The pause menu's Quit
The port's QUIT row opens a pop-up, which is read: Close Game, Main Menu,
Reload Save and Cancel, each with what it does. Choosing one of the first
three asks "Are you sure?": left and right go between Cancel (where it
starts) and the choice, A confirms, B goes back.

Scenes
Scenes start and end without any sound. Scenes can go quiet for a long time
between lines, so if you push the stick and don't move during one, the mod
says "A scene is still going": wait for the next line.

Don't save in the middle of a scene. The PC port lets you open the pause
menu and save while a scene is still going, but a game saved then can be
stuck when you load it: the scene starts again without the people in it,
and you can't move. If you open the pause menu while a scene may still be
going, the mod warns you, and says so again on Save.

In a battle, holding the left bumper does something else instead: press
the D-pad to hear about a Pokemon on the field, with its level, HP and
type. Left is your first Pokemon, up your second, right the foe's first
and down the foe's second.
Let go of the left bumper to close the list. The next time you hold it, it opens on the same group.

Getting about
Directions are given as the way to push the stick, because the camera
decides which way is which in this game. Steps are roughly a quarter of a second
of walking. When you walk into something and stop moving you hear a low
tap. "Exits" lead out of the area to the world map. Doors are named by
where they lead. The game does not give most people names, so
people are described by what they look like, for example "old woman",
"cook" or "rider", the way a sighted player would see them. If two look
alike they are numbered, like "man 1" and "man 2". Anyone it does not
recognise is called "someone". People are being given short descriptions
of how they look instead, such as "young man with spiky pink hair": when
you arrive somewhere with people Claude hasn't described yet, the mod
saves a picture of them (with "Pictures for new descriptions" on), and
Claude writes their descriptions from it when you ask. Anything still called "object" is something with a message when you press A at it.

Audio descriptions
In story scenes the mod also describes what happens on screen, in a sentence
or two, just before the line of dialogue it goes with, or when the talking
stops. Movies, such as the opening, are described as they play. How a place looks
is only read when you hold both bumpers. Claude writes them from
pictures of each scene, so only scenes Claude has seen have them. The
story is described from the opening movie through to the ending at the
Tower Colosseum. Press 9 to turn them off or back on; the mod remembers.

Pictures for new descriptions
While you play, the mod saves a small picture of the game at each new line
of dialogue, and every couple of seconds while a scene or movie plays with
nothing to read. They go in the captures folder, with a list of where you
were and what was being said. It doesn't take pictures in menus or battles,
and a line already pictured is not pictured again. Whenever you like, ask
Claude to write descriptions from them: Claude reads the folder directly,
so there is nothing to send. Press 8 to turn the pictures off or back on.
The folder can be emptied once Claude has written the descriptions.

Not done yet
- Reading every text on screen (T): the Dolphin version had a patch in the
  game for this, and the PC port runs the game as native code, so that
  patch cannot be used. The pause menu, the main menu, the help line under
  menus and item descriptions are read another way and work. Tell Claude
  about any screen that says nothing.
- Battle Now's team picking screen says nothing, and on the PC port it
  can stop responding; best avoided for now.
- Shops have not been tested on the PC port yet.

If the controller does nothing
The game only listens to the controller while its window is in front (unless
the launcher's background input setting is on). If you press a button while
another window is in front, the mod says so: press Alt and Tab until you hear
Pokemon Colosseum. The mod's keyboard keys are ignored while Alt or Ctrl is
held, so Alt+F4 closes the game without the mod saying anything.

If something reads wrongly
Everything spoken is also written to coloaccess.log in this folder (for XD,
to xdaccess.log in the xd folder). Tell
Claude what you were doing and roughly when, and it can look at the log.

Credits and licences
Made by RetroSanity. The PC port of Pokemon Colosseum and the Colosseum
Launcher are by chasem-dev (github.com/chasem-dev/colosseum-launcher), built
from the pkmn-colosseum decompilation (github.com/dougchansan/pkmn-colosseum);
the launcher sets up the PC port of Pokemon XD too.
Speech: Prism by ethindp (github.com/ethindp/prism, MPL 2.0; lib\prism.dll,
licences in lib\prism-licences), and the NVDA Controller Client. 3D sound:
Steam Audio (lib\phonon.dll, Apache 2.0, lib\SteamAudio-LICENSE.txt) and
OpenAL Soft (lib\openal_soft.dll, LGPL, lib\OpenAL-COPYING.txt).
Pokemon Colosseum and Pokemon XD belong to Nintendo, Creatures, GAME FREAK and
The Pokemon Company. This is a fan-made accessibility project with no game files in it.

The dev folder
The dev folder, if there is one, holds a helper Claude uses to test against
the running game. It is not needed to play, and a copy that has it is never
updated from GitHub.
