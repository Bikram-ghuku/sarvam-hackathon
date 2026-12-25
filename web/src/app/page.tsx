import Link from "next/link";
import { HeroDemo } from "@/components/HeroDemo";
import { Latency } from "@/components/Latency";
import { AccountLinks } from "@/components/AccountLinks";
import { Logo } from "@/components/Logo";
import { LANGS, LANG_ORDER } from "@/lib/langs";
import { StartCall } from "./start-call";

const wrap = "mx-auto w-full max-w-[1200px] px-6 md:px-8";
const h2 = "font-serif text-[36px] leading-[1.08] tracking-[-0.01em] md:text-[52px]";
const glass = "rounded-[18px] border border-white/[0.08] bg-white/[0.035] shadow-[inset_0_1px_0_rgb(255_255_255/0.05)] backdrop-blur-xl";
const focus = "focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-ember";
const navLink = `rounded-md transition-colors duration-150 hover:text-chalk ${focus}`;

export default function Home() {
  return (
    <div className="flex min-h-screen flex-col bg-night text-chalk">
      <Header />
      <Hero />
      <Steps />
      <Latency />
      <Checks />
      <ForFamilies />
      <Memory />
      <Questions />
      <Footer />
    </div>
  );
}

function Header() {
  return (
    <header className="sticky top-0 z-50 border-b border-white/[0.07] bg-[rgb(18_17_15/0.7)] backdrop-blur-xl">
      <div className={`${wrap} flex h-14 items-center justify-between`}>
        <Logo dark />
        <nav className="flex items-center gap-6 text-[14px] text-chalk-2">
          <a href="#how" className={`hidden sm:inline ${navLink}`}>How it works</a>
          <a href="#latency" className={`hidden md:inline ${navLink}`}>Timings</a>
          <a href="#family" className={`hidden sm:inline ${navLink}`}>For families</a>
          <a href="#questions" className={`hidden md:inline ${navLink}`}>Questions</a>
          <AccountLinks />
        </nav>
      </div>
    </header>
  );
}

function Hero() {
  return (
    <section className={`${wrap} pb-24 pt-16 md:pt-24`}>
      <div className="rise mx-auto max-w-[46rem] text-center">
        <h1 className="font-serif text-[44px] leading-[1.03] tracking-[-0.02em] md:text-[72px] md:tracking-[-0.03em]">
          Call your family in your language. They hear you in theirs.
        </h1>
        <p className="mx-auto mt-6 max-w-[36rem] text-[19px] leading-[1.55] text-chalk-2">
          A voice call in 11 Indian languages. In Hindi, Bengali and English, Setu translates
          while you are still talking, so the other person is never waiting for the end of your sentence.
        </p>
        <div className="mt-9 flex justify-center">
          <StartCall dark />
        </div>
        <p className="mt-5 text-[14px] text-chalk-3">One-to-one, in the browser. Share a code, nothing to install.</p>
      </div>

      <figure className="rise mt-16 [animation-delay:100ms]">
        <HeroDemo />
        <figcaption className="mt-3 text-center text-[13px] text-chalk-3">
          Rimi speaks Bengali, her grandmother reads Hindi. The cut points and readiness are the
          model&apos;s own on this sentence; the pace is illustrative.
        </figcaption>
      </figure>
    </section>
  );
}

function Steps() {
  const steps = [
    ["Heard", "Sarvam's speech recognition writes each word down as it is spoken, English words mixed into Hindi or Bengali included."],
    ["Cut", "A small model trained on 7,500 sentences scores every point between words. When a piece already means what it will mean at the end, Setu cuts. Never inside a number or a time."],
    ["Spoken", "Each piece is translated and read aloud in the listener's language at once. When the sentence ends, the whole line is translated again so the text reads as one."],
  ];
  return (
    <section id="how" className="scroll-mt-14 border-t border-white/[0.07]">
      <div className={`${wrap} grid gap-12 py-24 lg:grid-cols-[minmax(0,5fr)_minmax(0,7fr)] lg:gap-20`}>
        <div className="lg:sticky lg:top-28 lg:self-start">
          <h2 className={h2}>The translation starts before the sentence ends</h2>
          <p className="mt-5 max-w-[30rem] text-[17px] leading-[1.6] text-chalk-2">
            Waiting for every full stop makes every reply late. When a clause can stand on its
            own, Setu translates it while the speaker is still talking.{" "}
            <a href="#latency" className="text-chalk underline decoration-white/30 underline-offset-4 hover:decoration-chalk">See the measured timings</a>
          </p>
        </div>
        <ol className="grid gap-4">
          {steps.map(([t, d], i) => (
            <li key={t} className={`${glass} grid grid-cols-[96px_minmax(0,1fr)] gap-4 p-6`}>
              <span className="flex items-start gap-3 pt-0.5 text-[15px] font-medium">
                <span aria-hidden className={`mt-0.5 h-4 w-[3px] rounded-full ${i === 1 ? "bg-ember" : "bg-chalk-3/50"}`} />{t}
              </span>
              <p className="text-[16px] leading-[1.6] text-chalk-2">{d}</p>
            </li>
          ))}
        </ol>
      </div>
    </section>
  );
}

function Checks() {
  return (
    <section className="border-t border-white/[0.07]">
      <div className={`${wrap} grid items-center gap-12 py-24 lg:grid-cols-2 lg:gap-20`}>
        <div>
          <h2 className={h2}>Names and numbers come out right</h2>
          <p className="mt-5 max-w-[30rem] text-[17px] leading-[1.6] text-chalk-2">
            Relatives, places, days and amounts are compared with what was said before anything
            is spoken. If Dida comes back as Dadi, or an amount changes, Setu corrects the line or
            asks the other translation model, and marks it on screen.
          </p>
        </div>
        <figure className={`${glass} p-6`}>
          <p className="text-[13px] text-chalk-3">Bengali → Hindi, an example of the check</p>
          <p lang="bn" className="mt-3 text-[17px] text-chalk-2">দিদা বলেছে আড়াই হাজার টাকা পাঠাবে</p>
          <div className="mt-5 grid gap-3">
            <div className="rounded-xl border border-white/[0.06] bg-white/[0.02] px-4 py-3">
              <p className="text-[12px] text-chalk-3">First translation</p>
              <p lang="hi" className="mt-1 text-[20px] text-chalk-3 line-through decoration-ember/70">दादी ने कहा है कि ढाई हज़ार रुपये भेजेंगी</p>
            </div>
            <div className="rounded-xl border border-white/[0.1] bg-white/[0.05] px-4 py-3">
              <p className="text-[12px] text-chalk-3">Spoken</p>
              <p lang="hi" className="mt-1 text-[20px] text-chalk">दीदा ने कहा है कि ढाई हज़ार रुपये भेजेंगी</p>
              <p className="mt-2 font-mono text-[12px] text-ember">kept Dida · amount 2,500 matches</p>
            </div>
          </div>
        </figure>
      </div>
    </section>
  );
}

function ForFamilies() {
  const points = [
    ["Large text in their own script", "Devanagari, Bengali, Tamil, Telugu and the other Indian scripts, set large, with the original underneath for anyone who wants to check."],
    ["A voice, if reading is hard", "Each line is read aloud in a calm voice. The listener never hears the other language underneath it."],
    ["Nothing to set up", "Send the code on WhatsApp. They join from the browser on their phone."],
  ];
  return (
    <section id="family" className="scroll-mt-14 border-t border-white/[0.07]">
      <div className={`${wrap} py-24`}>
        <h2 className={`max-w-[40rem] ${h2}`}>Made for the grandparent on the other end</h2>
        <div className="mt-12 grid gap-4 lg:grid-cols-[minmax(0,7fr)_minmax(0,5fr)]">
          <figure className={`${glass} flex flex-col justify-between p-8`}>
            <p className="text-[13px] text-chalk-3">What Dida reads when Arjun speaks Hindi</p>
            <p lang="bn" className="mt-6 text-[34px] leading-[1.35] md:text-[40px]">
              আমি এয়ারপোর্টে চলে আসব, তুমি গেটে দাঁড়িয়ো।
            </p>
            <p lang="hi" className="mt-6 border-t border-white/[0.07] pt-4 text-[16px] text-chalk-3">
              मैं एयरपोर्ट आ जाऊँगा, आप गेट पर रुकना।
            </p>
          </figure>
          <ul className="grid gap-4">
            {points.map(([t, d]) => (
              <li key={t} className={`${glass} p-6`}>
                <h3 className="text-[17px] font-medium">{t}</h3>
                <p className="mt-2 text-[15px] leading-[1.6] text-chalk-2">{d}</p>
              </li>
            ))}
          </ul>
        </div>
        <div className="mt-6 flex flex-wrap gap-2">
          {LANG_ORDER.map((l) => (
            <span key={l} className="inline-flex h-9 items-center gap-2 rounded-lg border border-white/[0.08] px-3 text-[14px] text-chalk-2">
              <span lang={l} className="text-chalk">{LANGS[l].native}</span>
              {l !== "en" && <span className="text-chalk-3">{LANGS[l].name}</span>}
            </span>
          ))}
          <span className="inline-flex h-9 items-center px-2 text-[14px] text-chalk-3">any pair, either way</span>
        </div>
      </div>
    </section>
  );
}

function Memory() {
  const dot = <span aria-hidden className="mt-[9px] size-1.5 shrink-0 rounded-full bg-ember" />;
  return (
    <section className="border-t border-white/[0.07]">
      <div className={`${wrap} grid items-center gap-12 py-24 lg:grid-cols-2 lg:gap-20`}>
        <div>
          <h2 className={h2}>Remember what was said</h2>
          <p className="mt-5 max-w-[30rem] text-[17px] leading-[1.6] text-chalk-2">
            After the call, Setu keeps the conversation in both languages and writes a short
            summary with the things to follow up on, so the flight on Tuesday is there the next
            time you call.
          </p>
          <Link href="/home#calls" className={`mt-7 inline-flex h-11 items-center rounded-[10px] border border-white/[0.1] px-4 text-[15px] font-medium transition-colors duration-150 hover:bg-white/[0.06] ${focus}`}>
            See past calls
          </Link>
        </div>
        <figure className={`${glass} p-6`}>
          <div className="flex items-baseline justify-between text-[13px] text-chalk-3">
            <span className="text-chalk-2">Call with Dida</span>
            <span className="font-mono">Sun 21 Dec · 14 min</span>
          </div>
          <p className="mt-4 text-[17px] leading-[1.6]">
            Dida is flying in on Tuesday at ten in the morning, and Arjun will meet her at the
            gate. Rimi&apos;s results come out on Thursday.
          </p>
          <p className="mt-6 text-[13px] text-chalk-3">For next time</p>
          <ul className="mt-2 grid gap-2 text-[16px] text-chalk-2">
            <li className="flex gap-3">{dot}Check Dida&apos;s flight time on Monday evening</li>
            <li className="flex gap-3">{dot}Ask Rimi how the results went</li>
          </ul>
        </figure>
      </div>
    </section>
  );
}

function Questions() {
  const qa = [
    ["Does the other person need to install anything?", "No. They open the link or type the code in any browser, on a phone or a computer, and pick their language."],
    ["Which languages work?", "Hindi, Bengali, English, Tamil, Telugu, Marathi, Gujarati, Kannada, Malayalam, Punjabi and Odia, in any pair. Between Hindi, Bengali and English, Setu starts translating mid-sentence, including speech that mixes English words into Hindi or Bengali; the other languages are translated a sentence at a time. If both people speak the same language, Setu passes their voices straight through."],
    ["How long does the other person wait?", "On our four measured sentences, the translated voice started between 0.7 s before and 2.1 s after the speaker stopped, and finished 4.2 to 7.6 s after. Captions come about half a second before the voice. The timings section above shows each one."],
    ["How many people can join a call?", "Two. Setu is built for one-to-one calls, so each person hears exactly one voice, in their own language."],
    ["What if a translation gets a name or a number wrong?", "Setu checks relatives, places, days and amounts against what was said, and corrects or retranslates the line. Corrected lines are marked on screen."],
    ["What happens to the conversation?", "The transcript and translations of each call are kept on the Setu server, so the summary and follow-ups show up later on your dashboard."],
  ];
  return (
    <section id="questions" className="scroll-mt-14 border-t border-white/[0.07]">
      <div className={`${wrap} grid gap-12 py-24 lg:grid-cols-[minmax(0,4fr)_minmax(0,7fr)] lg:gap-20`}>
        <h2 className={h2}>Questions</h2>
        <div className="border-b border-white/[0.07]">
          {qa.map(([q, a]) => (
            <details key={q} className="group border-t border-white/[0.07] py-5">
              <summary className={`flex cursor-pointer list-none items-center justify-between gap-6 rounded-md text-[17px] font-medium ${focus} [&::-webkit-details-marker]:hidden`}>
                {q}
                <svg viewBox="0 0 24 24" aria-hidden className="size-[18px] shrink-0 text-chalk-3 transition-transform duration-200 ease-out group-open:rotate-45" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round">
                  <path d="M12 5v14M5 12h14" />
                </svg>
              </summary>
              <p className="mt-3 max-w-[40rem] text-[16px] leading-[1.6] text-chalk-2">{a}</p>
            </details>
          ))}
        </div>
      </div>
    </section>
  );
}

function Footer() {
  return (
    <footer className="border-t border-white/[0.07]">
      <div className={`${wrap} py-24 text-center`}>
        <h2 className={`mx-auto max-w-[36rem] ${h2}`}>Call the person you have been meaning to call</h2>
        <div className="mt-9 flex justify-center">
          <StartCall dark />
        </div>
      </div>
      <div className={`${wrap} flex flex-col gap-2 border-t border-white/[0.07] py-6 text-[13px] text-chalk-3 sm:flex-row sm:justify-between`}>
        <span>Setu means bridge</span>
        <span>Speech, translation and voice by Sarvam AI</span>
      </div>
    </footer>
  );
}
