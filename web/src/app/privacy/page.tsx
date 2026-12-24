import type { Metadata } from "next";
import { LegalPage, LegalTable, code, type LegalSection } from "@/components/legal/LegalPage";
import { pageMetadata } from "@/lib/siteMeta";

export const metadata: Metadata = pageMetadata({
  title: "Privacy",
  description: "What Ryurexflipper stores about you, why, for how long, who else sees it, and how to get a copy or have it deleted.",
  path: "/privacy",
});

const strong = "text-rytext";
const link = "text-accent hover:underline";
const CONTACT = "ryurex@duck.com";
const list = "list-disc space-y-1 pl-5";

const sections: LegalSection[] = [
  {
    id: "who",
    title: "Who runs this",
    body: (
      <>
        <p>
          I am Ryurexflipper, a private person in the Netherlands, and I am the data controller for ryurexflipper.bond, its API and the
          Discord bot. For anything about privacy, mail{" "}
          <a href={`mailto:${CONTACT}`} className={link}>
            {CONTACT}
          </a>
          .
        </p>
        <p>
          The code is open source. If you run your own copy of it, you are the one in charge of that copy and none of its data reaches me.
          This policy is only about the hosted service.
        </p>
      </>
    ),
  },
  {
    id: "table",
    title: "What is stored",
    body: (
      <>
        <p>
          Only what the features you use need. The legal basis is the GDPR article 6 ground: contract means the service you asked for,
          legitimate interest means keeping the service safe and running.
        </p>
        <LegalTable
          head={["Data", "What it is for", "Kept"]}
          rows={[
            [
              "Discord user ID and display name",
              "Telling accounts apart and keeping your data separate (contract)",
              "While the account exists",
            ],
            [
              "API key (as a hash)",
              "Logging in from the site, the plugin and the desktop app. Only a one-way hash is stored, so the key cannot be read back. You see it once when it is issued (contract, security)",
              "Until you delete it or replace it",
            ],
            [
              "Login sessions",
              "Staying logged in on the website (contract, security)",
              "30 days, or until you log out",
            ],
            [
              "Synced data",
              "Favourites, blocklist, price alerts, paper trades, flip tracker entries, chart layouts, filter presets (contract)",
              "While the account exists",
            ],
            [
              "Optional profile fields",
              "Display name, time zone, picture link, theme (contract, consent for the optional ones)",
              "While the account exists",
            ],
            [
              "GE fills from the plugin",
              "Item, quantity, price and time of offers you choose to send. Off by default (consent)",
              "While the account exists",
            ],
            [
              "API usage log",
              "Key id and endpoint, to find abuse and faults. No IP address for requests made with a key; a shortened IP for the rest (legitimate interest)",
              "30 days",
            ],
            [
              "Web server logs",
              "Shortened IP, browser type and page. The error log can hold a full IP next to an error (legitimate interest)",
              "14 days",
            ],
            [
              "Discord verification requests",
              "Your Discord ID, username and what you typed in the form, to protect the server from spam (legitimate interest)",
              "Text wiped 30 days after the decision, record deleted after 90 days, unreviewed requests close after 30 days",
            ],
            [
              "Backups",
              "Recovering from a crash or a mistake (legitimate interest). See the backups section",
              "On the server: daily copies 14 days, weekly copies last 2. Offsite: at most 45 days",
            ],
          ]}
        />
        <p>I do not ask for your real name, address, payment details or your RuneScape password.</p>
      </>
    ),
  },
  {
    id: "logs",
    title: "Logs and IP addresses",
    body: (
      <>
        <p>
          Requests that carry your API key are logged without any IP address. Nothing in the logs links your IP to your account or your game
          name. Requests without a valid key, and failed ones, keep only a shortened address (the last part is cut off), and so does the web
          server’s access log.
        </p>
        <p>
          The full address exists only while a request is being handled, and in the web server’s error log, which is kept for 14 days. The
          bot filter in front of the site and the system journal can also hold addresses, for at most 14 days.
        </p>
      </>
    ),
  },
  {
    id: "plugin",
    title: "RuneLite plugin",
    body: (
      <>
        <p>
          The plugin connects your RuneLite client to this service. ryurexflipper.bond is a third-party server and RuneLite shows its own
          warning before you connect.
        </p>
        <ul className={list}>
          <li>
            <strong className={strong}>Connecting:</strong> the plugin sends your API key with its requests, and syncs your favourites,
            blocklist, watchlist and alerts with your account. Like any request, it reaches the server with your IP address, handled as
            described under logs.
          </li>
          <li>
            <strong className={strong}>GE fills:</strong> sent only if you turn on “Send my GE offers” (off by default). No RuneScape
            account name is sent, only a hash of your profile key so your own offers can be matched. Turn it off whenever you like.
          </li>
          <li>
            <strong className={strong}>Looking up an item:</strong> when you open an item in the panel, the item id goes to the server
            together with your key. Nothing from the game screen, chat or your character is sent.
          </li>
          <li>
            <strong className={strong}>Icons:</strong> item icons come from RuneLite’s public mirror on jsDelivr. That request goes to
            jsDelivr, not to me, and carries no key or account data.
          </li>
          <li>
            <strong className={strong}>On your computer:</strong> your flip log and plugin settings stay in the plugin’s own folder.
            Disconnecting in the panel stops all sending.
          </li>
        </ul>
        <p>The plugin is free. No feature needs payment.</p>
      </>
    ),
  },
  {
    id: "picks",
    title: "Picks and market data",
    body: (
      <p>
        The Picks, scans and charts are built from public price data. Since December 2026 the server also records its own top Picks every
        15 minutes and checks later whether they would have filled, so their real results can be measured and shown. That record holds items,
        prices and times only. It has no account, key or IP address in it, and it is not linked to any user.
      </p>
    ),
  },
  {
    id: "members",
    title: "Public Members list",
    body: (
      <>
        <p>
          The Members page can list display names, and the footer shows how many there are. Your name appears there only if you switch on
          “Show my display name on the public Members list” in your account settings. It is off by default and you can switch it off again.
          Only the display name is shown, never your Discord ID. Search engines are told not to index the page, but anyone who opens it can
          see the names.
        </p>
      </>
    ),
  },
  {
    id: "recipients",
    title: "Who else gets data",
    body: (
      <ul className={list}>
        <li>
          <strong className={strong}>Hetzner Online GmbH</strong> hosts the server in Helsinki, Finland (EU/EEA), as my processor under a
          data processing agreement.
        </li>
        <li>
          <strong className={strong}>Discord Inc.</strong> (USA) runs the login and the Discord server. When you sign in your browser talks
          to Discord under Discord’s own privacy policy. Discord uses EU standard contractual clauses for transfers.
        </li>
        <li>
          <strong className={strong}>OSRS Wiki Prices API</strong> supplies public prices. My server fetches them and sends no personal
          data.
        </li>
        <li>
          <strong className={strong}>Your picture link</strong>, if you set one, is loaded by your own browser from the address you gave,
          so that host sees your IP. Nobody else’s browser loads it.
        </li>
      </ul>
    ),
  },
  {
    id: "no-tracking",
    title: "No ads, analytics or selling",
    body: (
      <p>
        I do not sell data, show ads, or use analytics or tracking services. The site loads no third-party scripts, fonts or images.
      </p>
    ),
  },
  {
    id: "storage",
    title: "Cookies and browser storage",
    body: (
      <>
        <p>
          There are no advertising, analytics or tracking cookies. What is listed here is needed to run the site or to remember a choice you
          made, which the Dutch cookie rule (Telecommunicatiewet 11.7a) allows without asking, so there is no banner. If that changes, I
          will ask first.
        </p>
        <LegalTable
          head={["Name", "What it does", "How long"]}
          rows={[
            [
              <code key="a" className={code}>
                techaro.lol-anubis-cookie-verification
              </code>,
              "Set by the Anubis bot filter in front of the site, so repeat visits are not challenged again. Holds a signed token, not your identity",
              "30 minutes",
            ],
            [
              <code key="b" className={code}>
                techaro.lol-anubis-auth
              </code>,
              "Also Anubis, set only after you pass the check",
              "Up to 24 hours",
            ],
            [
              <>
                <code className={code}>ryurex_api_key</code>, <code className={code}>ryurex_session_token</code>,{" "}
                <code className={code}>ryurex_user_session_token</code>
              </>,
              "Local storage. Your key and session, so you stay logged in",
              "Until you log out or clear site data",
            ],
            [
              <>
                Other <code className={code}>ryurex…</code> keys
              </>,
              "Local storage. Theme, page width, chart choices, favourites, scan history, auto-sync setting. Nothing is sent until you sync",
              "Until you clear site data",
            ],
          ]}
        />
        <p>You can clear all of it in your browser’s site data settings.</p>
      </>
    ),
  },
  {
    id: "backups",
    title: "Backups",
    body: (
      <>
        <p>
          Since December 2026 the server makes routine backups. Every day it copies the account and synced-data databases and the key
          registry (hashes only), and keeps each copy for 14 days. Every week it copies the large price database, which also holds the API
          usage log, and keeps the last two.
        </p>
        <p>
          An encrypted copy of the newest backups is also stored at an offsite backup location, where copies are kept for
          at most 45 days. Backup files are readable only by
          me. A one-off copy made for maintenance is deleted within 30 days.
        </p>
        <p>
          If you delete your data, it disappears from the live system right away and from the backups when their copies expire, at most
          45 days later.
        </p>
      </>
    ),
  },
  {
    id: "discord-bot",
    title: "Discord bot",
    body: (
      <>
        <ul className={list}>
          <li>
            The bot reads messages in the server so it can answer commands that start with <code className={code}>!</code> or a slash. It
            stores no message content except what a command needs to run.
          </li>
          <li>Verification requests keep your Discord ID, username and form answers for the periods in the table above.</li>
          <li>
            <code className={code}>!apikey</code> in the #api channel gives you a key. <code className={code}>!mydata</code> sends you a
            copy of your data in a direct message. <code className={code}>!deletedata</code> deletes everything I hold about you and asks
            you to type a confirmation phrase first.
          </li>
        </ul>
        <p>Discord keeps its own records of your messages under its own policy, which I do not control.</p>
      </>
    ),
  },
  {
    id: "security",
    title: "Security",
    body: (
      <ul className={list}>
        <li>All traffic uses HTTPS. The internal services can only be reached through the web server.</li>
        <li>Each account’s data sits in its own database file and is only returned to the holder of that account’s key.</li>
        <li>Server access is limited to me, with key-based login.</li>
        <li>
          If a breach puts your rights at risk, I report it to the Dutch data protection authority within 72 hours and tell the people
          affected.
        </li>
      </ul>
    ),
  },
  {
    id: "rights",
    title: "Your rights",
    body: (
      <>
        <p>
          <strong className={strong}>Do it yourself:</strong> when you are logged in, the account panel has{" "}
          <strong className={strong}>Download my data</strong> and <strong className={strong}>Delete my data</strong>. In the Discord
          server use <code className={code}>!mydata</code> and <code className={code}>!deletedata</code>. Deleting also removes your API key
          and logs you out everywhere.
        </p>
        <p>Under the GDPR you can also ask me to:</p>
        <ul className={list}>
          <li>show you what I hold and give you a copy;</li>
          <li>correct what is wrong;</li>
          <li>delete your data;</li>
          <li>stop processing that rests on legitimate interest, or withdraw a consent you gave.</li>
        </ul>
        <p>
          Mail{" "}
          <a href={`mailto:${CONTACT}`} className={link}>
            {CONTACT}
          </a>{" "}
          from the address or Discord account the request is about, or message me in the Discord server. I answer within one month and may
          need to check it is really you first.
        </p>
        <p>
          If you think I handle your data wrongly you can complain to the{" "}
          <a href="https://autoriteitpersoonsgegevens.nl" target="_blank" rel="noopener noreferrer" className={link}>
            Autoriteit Persoonsgegevens
          </a>{" "}
          or to the authority in your own country.
        </p>
      </>
    ),
  },
  {
    id: "age",
    title: "Age",
    body: (
      <p>
        The service is not meant for anyone under 16. If you are under 16, please do not make an account. If one exists, tell me and I will
        delete it.
      </p>
    ),
  },
  {
    id: "changes",
    title: "Changes",
    body: (
      <p>
        When what I collect changes, I update this page and the date at the top. For bigger changes I also post a note in the Discord
        server. The rules against scraping and AI training are in the{" "}
        <a href="/terms" className={link}>
          terms
        </a>
        .
      </p>
    ),
  },
];

export default function PrivacyPage() {
  return (
    <LegalPage
      title="Privacy Policy"
      updated="23 December 2026"
      summaryTitle="Short version"
      summary={
        <p>
          I store your Discord ID, a hash of your API key and the data you choose to sync, on a server in Finland. Logs are kept for
          weeks, not years. Backups exist and expire within 45 days. No ads, no analytics, no selling. You can download or delete your
          data yourself at any time.
        </p>
      }
      glance={[
        { label: "Stored", value: "Discord ID, hashed key, synced favourites, alerts and trades" },
        { label: "Where", value: "Hetzner, Helsinki (EU)" },
        { label: "Never", value: "Ads, analytics, third-party scripts, selling data" },
        { label: "Your control", value: "Download or delete in your account, or !mydata and !deletedata" },
      ]}
      sections={sections}
    />
  );
}
