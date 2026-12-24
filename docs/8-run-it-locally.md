# Run it locally

You can run the whole Ryurexflipper setup on your own PC: the RuneLite plugin, the Ryurex Ultimate Flipper GUI App and a local copy of the website. They show the same data. You can also stay connected to ryurexflipper.bond, so your lists and flips sync with your account.

You still need the internet for prices, and an `!apikey` key to log in to the app.

## Steps

1. [Install an edition](10-install-and-update.md) and log in with your `!apikey` key.
2. Press **Local Dashboard**. If Docker is installed, the app asks how to run the website:

   | Choice | What happens |
   |---|---|
   | **Start locally** | The services run on Windows itself and stop when you close the app. |
   | **Start with Docker** | The app builds and starts one container. See [Docker](11-docker.md). |

   Without Docker the website starts locally straight away. If you built the app with `-NoWebsite`, only **Start with Docker** is available.
3. The website opens at <http://127.0.0.1:3670>. It can only be reached from your own PC.
4. To use the RuneLite plugin with it, make a local API key in the app and set **Server** to **Local (127.0.0.1:3420)** in the plugin. See [How to make a local API key](3-user-guide-desktop-app.md#how-to-make-a-local-api-key).
5. Turn on **Send my GE offers** in the plugin to track your flips.

Use one edition at a time, because both use the same ports.

## Only on your PC, or synced with your account

The **Local** and **VPS** buttons in the bottom bar of the app decide this. The plugin has its own **Server** setting.

| App | Plugin | What you get |
|---|---|---|
| Local | Local | App, local website and plugin work together. Your lists and flips stay on your PC. |
| VPS | Local | The same, and the app also syncs your lists, alerts and flips with ryurexflipper.bond. |
| VPS | VPS | App and plugin both use your account on ryurexflipper.bond. |

More about what is synced: [Account and sync](6-account-and-sync.md).

Something wrong? See [Troubleshooting](13-troubleshooting.md). Ryurexflipper shows information and estimates. It is not financial advice.
