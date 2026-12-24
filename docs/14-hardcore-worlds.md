# Hardcore Worlds

Hardcore Worlds have their own Grand Exchange with their own prices. Ryurexflipper keeps them apart from the main game: prices, flips and profit are never mixed. You switch between OSRS and HCW in the app and on the website, and the plugin follows the world you are on.

## Switch it off

| Part | How |
|---|---|
| Desktop app | **Settings**, **Hardcore Worlds support** |
| RuneLite plugin | Turn off **Hardcore Worlds support** in the plugin config |
| Your own copy from the source code | Put `RYUREX_HCW=0` and `NEXT_PUBLIC_HCW=0` in `.env`. With Docker, then run `docker compose up --build -d`. Without Docker, run the `setup` and `all` steps again. |

`RYUREX_HCW` is for the engine and `NEXT_PUBLIC_HCW` for the website. Your main game data does not change, and you can switch it on again in the same way.
