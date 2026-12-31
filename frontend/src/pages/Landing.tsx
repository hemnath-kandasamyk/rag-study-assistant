import { Link } from "react-router-dom";
import {
  ArrowDown,
  ArrowRight,
  BookMarked,
  CheckCircle2,
  FileText,
  GraduationCap,
  Lock,
  MessageCircleQuestion,
  ShieldCheck,
  Sparkles,
  UploadCloud,
} from "lucide-react";
import { preloadChatPage } from "../lib/lazyPages";

// FR-2: the three feature cards
const FEATURES = [
  {
    title: "Ask",
    description:
      "Ask any study question, just like you would ask a tutor. You get clear, simple answers with examples, and follow-up questions remember what you were talking about.",
    points: ["Streaming answers", "Follow-up questions"],
    Icon: MessageCircleQuestion,
    iconClass: "bg-indigo-50 text-indigo-600 ring-indigo-100",
  },
  {
    title: "Upload",
    description:
      "Drop in your PDF, PPTX, DOCX or TXT notes (up to 20 MB each). We read the text, split it into small pieces and keep it in your own private notes library.",
    points: ["PDF · PPTX · DOCX · TXT", "Up to 20 MB per file"],
    Icon: UploadCloud,
    iconClass: "bg-emerald-50 text-emerald-600 ring-emerald-100",
  },
  {
    title: "Cited answers",
    description:
      "Answers from your notes show the exact file and page or slide, like “DBMS_Unit2.pptx, Slide 7”. If it isn't in your notes, we say so first and then give a general answer.",
    points: ["Exact file + page or slide", "No invented citations"],
    Icon: BookMarked,
    iconClass: "bg-amber-50 text-amber-600 ring-amber-100",
  },
];

const STEPS = [
  { number: "1", title: "Upload your notes", text: "PDF, PPTX, DOCX or TXT — drag and drop or pick files." },
  { number: "2", title: "Ask a question", text: "Type it the way you would ask a friend or tutor." },
  { number: "3", title: "Get a cited answer", text: "Read the answer with its exact file and page or slide." },
];

const TRUST_POINTS = [
  "No sign-up needed",
  "PDF, PPTX, DOCX & TXT",
  "Cites file + page or slide",
];

const ctaFocus =
  "focus:outline-none focus-visible:ring-2 focus-visible:ring-indigo-500 focus-visible:ring-offset-2";

// Landing page (FR-1, FR-2, FR-3): project name, pitch, Start Studying button, feature cards
export default function Landing() {
  return (
    <div className="min-h-dvh bg-slate-50 text-slate-900">
      {/* ---------------- Sticky header ---------------- */}
      <header className="sticky top-0 z-40 border-b border-slate-200/70 bg-white/80 backdrop-blur-md">
        <div className="mx-auto flex h-16 w-full max-w-6xl items-center justify-between gap-3 px-5 sm:px-6">
          <Link
            to="/"
            className={`flex min-w-0 items-center gap-2.5 rounded-lg ${ctaFocus}`}
            aria-label="RAG Study Assistant home"
          >
            <span className="grid h-9 w-9 shrink-0 place-items-center rounded-xl bg-gradient-to-br from-indigo-600 to-indigo-500 text-white shadow-sm shadow-indigo-600/30">
              <GraduationCap className="h-5 w-5" aria-hidden="true" />
            </span>
            <span className="truncate text-[15px] font-bold tracking-tight sm:text-base">
              RAG Study Assistant
            </span>
          </Link>

          <nav className="flex shrink-0 items-center gap-1 sm:gap-2" aria-label="Main">
            <a
              href="#features"
              className={`hidden rounded-lg px-3 py-2 text-sm font-medium text-slate-600 transition-colors hover:text-indigo-700 sm:inline-flex ${ctaFocus}`}
            >
              Features
            </a>
            <a
              href="#how-it-works"
              className={`hidden rounded-lg px-3 py-2 text-sm font-medium text-slate-600 transition-colors hover:text-indigo-700 sm:inline-flex ${ctaFocus}`}
            >
              How it works
            </a>
            <Link
              to="/chat"
              onPointerEnter={preloadChatPage}
              onFocus={preloadChatPage}
              className={`ml-1 inline-flex items-center gap-1.5 rounded-full border border-indigo-200 bg-indigo-50 px-4 py-1.5 text-sm font-semibold text-indigo-700 shadow-sm transition-colors hover:border-indigo-300 hover:bg-indigo-100 ${ctaFocus}`}
            >
              Open chat <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
            </Link>
          </nav>
        </div>
      </header>

      <main>
      {/* ---------------- Hero ---------------- */}
      <section className="relative overflow-hidden bg-gradient-to-b from-indigo-50 via-white to-slate-50">
        {/* soft background blobs + subtle dot grid */}
        <div
          aria-hidden="true"
          className="pointer-events-none absolute inset-0 bg-dot-grid [mask-image:radial-gradient(ellipse_at_top,black,transparent_70%)]"
        />
        <div
          aria-hidden="true"
          className="pointer-events-none absolute -top-28 left-1/2 h-80 w-[44rem] -translate-x-1/2 rounded-full bg-indigo-200/50 blur-3xl"
        />
        <div
          aria-hidden="true"
          className="pointer-events-none absolute -right-24 top-40 h-72 w-72 rounded-full bg-sky-200/40 blur-3xl"
        />

        <div className="relative mx-auto grid w-full max-w-6xl items-center gap-14 px-5 pb-16 pt-12 sm:px-6 lg:grid-cols-[1.05fr_0.95fr] lg:gap-10 lg:pb-24 lg:pt-20">
          {/* Left: pitch + call to action */}
          <div className="text-center lg:text-left">
            <span className="inline-flex items-center gap-2 rounded-full border border-indigo-200 bg-white/80 px-3.5 py-1.5 text-xs font-semibold text-indigo-700 shadow-sm">
              <Sparkles className="h-3.5 w-3.5" aria-hidden="true" />
              AI study assistant · Answers from your own notes
            </span>

            <h1 className="mt-5 text-4xl font-extrabold leading-[1.1] tracking-tight text-slate-900 sm:text-5xl lg:text-[3.4rem]">
              Turn your notes into{" "}
              <span className="bg-gradient-to-r from-indigo-600 via-indigo-500 to-sky-500 bg-clip-text text-transparent">
                answers you can trust.
              </span>
            </h1>

            <p className="mx-auto mt-5 max-w-xl text-lg leading-relaxed text-slate-600 lg:mx-0">
              Ask any study question, or upload your PDF, PPTX, DOCX and TXT notes to get answers
              from your own material — with the exact page or slide cited.
            </p>

            <div className="mt-8 flex flex-col items-center gap-3 sm:flex-row sm:justify-center lg:justify-start">
              <Link
                to="/chat"
                onPointerEnter={preloadChatPage}
                onFocus={preloadChatPage}
                className={`inline-flex w-full items-center justify-center gap-2 rounded-xl bg-indigo-600 px-7 py-3.5 text-base font-semibold text-white shadow-lg shadow-indigo-600/25 transition-all hover:-translate-y-0.5 hover:bg-indigo-500 hover:shadow-xl hover:shadow-indigo-600/30 sm:w-auto ${ctaFocus}`}
              >
                Start Studying
                <ArrowRight className="h-5 w-5" aria-hidden="true" />
              </Link>
              <a
                href="#how-it-works"
                className={`inline-flex w-full items-center justify-center gap-2 rounded-xl border border-slate-200 bg-white/70 px-5 py-3.5 text-sm font-semibold text-slate-700 shadow-sm transition-colors hover:border-indigo-200 hover:bg-white hover:text-indigo-700 sm:w-auto ${ctaFocus}`}
              >
                See how it works
                <ArrowDown className="h-4 w-4" aria-hidden="true" />
              </a>
            </div>

            <ul className="mt-7 flex flex-wrap items-center justify-center gap-x-5 gap-y-2 text-sm text-slate-600 lg:justify-start">
              {TRUST_POINTS.map((point) => (
                <li key={point} className="inline-flex items-center gap-1.5">
                  <CheckCircle2 className="h-4 w-4 text-emerald-500" aria-hidden="true" />
                  {point}
                </li>
              ))}
            </ul>
          </div>

          {/* Right: a static preview of the chat (pure HTML, no image needed).
              It is decorative: the same points are written out in the feature cards below. */}
          <div aria-hidden="true" className="relative mx-auto w-full max-w-md lg:max-w-none">
            <div
              aria-hidden="true"
              className="absolute -inset-4 -z-10 rounded-[2rem] bg-gradient-to-tr from-indigo-200/70 via-sky-100/60 to-transparent blur-2xl"
            />
            <div className="relative rounded-3xl border border-slate-200/80 bg-white/90 p-4 shadow-2xl shadow-indigo-900/10 backdrop-blur sm:p-5">
              {/* fake window header */}
              <div className="flex items-center gap-1.5 border-b border-slate-100 pb-3">
                <span aria-hidden="true" className="h-2.5 w-2.5 rounded-full bg-red-300" />
                <span aria-hidden="true" className="h-2.5 w-2.5 rounded-full bg-amber-300" />
                <span aria-hidden="true" className="h-2.5 w-2.5 rounded-full bg-emerald-300" />
                <span className="ml-2 text-xs font-medium text-slate-500">Study chat</span>
                <span className="ml-auto inline-flex items-center gap-1.5 rounded-full bg-emerald-50 px-2 py-0.5 text-[10px] font-semibold text-emerald-700 ring-1 ring-emerald-100">
                  <span aria-hidden="true" className="h-1.5 w-1.5 rounded-full bg-emerald-500" />
                  Notes ready
                </span>
              </div>

              <div className="space-y-4 pt-4">
                {/* Example 1: answer from notes with a citation */}
                <div className="flex justify-end">
                  <div className="max-w-[85%] rounded-2xl rounded-br-md bg-indigo-600 px-3.5 py-2 text-sm text-white shadow-sm">
                    What is Second Normal Form (2NF)?
                  </div>
                </div>
                <div className="flex gap-2.5">
                  <span className="grid h-7 w-7 shrink-0 place-items-center rounded-lg bg-indigo-50 text-indigo-600 ring-1 ring-indigo-100">
                    <Sparkles className="h-3.5 w-3.5" aria-hidden="true" />
                  </span>
                  <div className="min-w-0 flex-1 rounded-2xl rounded-tl-md border border-slate-200 bg-white px-3.5 py-2.5 text-sm leading-relaxed text-slate-700 shadow-sm">
                    <p>
                      A table is in <strong className="text-slate-900">2NF</strong> when it is in
                      1NF and every non-key column depends on the{" "}
                      <strong className="text-slate-900">whole</strong> primary key — no partial
                      dependencies.
                    </p>
                    <div className="mt-2 flex flex-wrap items-center gap-1.5">
                      <span className="mr-0.5 text-[10px] font-semibold uppercase tracking-wide text-slate-500">
                        Sources
                      </span>
                      <span className="inline-flex items-center gap-1 rounded-full border border-indigo-200 bg-indigo-50 px-2 py-0.5 text-[11px] font-medium text-indigo-700">
                        <FileText className="h-3 w-3" aria-hidden="true" /> DBMS_Unit2.pptx, Slide 7
                      </span>
                    </div>
                  </div>
                </div>

                {/* Example 2: not in the notes -> labelled general answer */}
                <div className="flex justify-end">
                  <div className="max-w-[85%] rounded-2xl rounded-br-md bg-indigo-600 px-3.5 py-2 text-sm text-white shadow-sm">
                    Who won the 1998 World Cup?
                  </div>
                </div>
                <div className="flex gap-2.5">
                  <span className="grid h-7 w-7 shrink-0 place-items-center rounded-lg bg-indigo-50 text-indigo-600 ring-1 ring-indigo-100">
                    <Sparkles className="h-3.5 w-3.5" aria-hidden="true" />
                  </span>
                  <div className="min-w-0 flex-1 rounded-2xl rounded-tl-md border border-dashed border-slate-300 bg-slate-50 px-3.5 py-2.5 text-sm leading-relaxed text-slate-600">
                    <p className="font-medium text-slate-800">This isn't in your notes.</p>
                    <p className="mt-0.5">
                      France won the 1998 FIFA World Cup.{" "}
                      <span className="text-slate-500">(General answer, not from your notes.)</span>
                    </p>
                  </div>
                </div>
              </div>
            </div>
          </div>
        </div>
      </section>

      {/* ---------------- Feature cards (FR-2) ---------------- */}
      <section id="features" className="scroll-mt-20">
        <div className="mx-auto w-full max-w-6xl px-5 py-16 sm:px-6 lg:py-20">
          <div className="mx-auto max-w-2xl text-center">
            <p className="text-xs font-semibold uppercase tracking-widest text-indigo-600">
              Built for exam prep
            </p>
            <h2 className="mt-2 text-3xl font-bold tracking-tight text-slate-900 sm:text-4xl">
              Everything you need to study smarter
            </h2>
            <p className="mt-3 text-base leading-relaxed text-slate-600">
              Three simple ideas: ask freely, upload your material, and always know where an
              answer came from.
            </p>
          </div>

          <div className="mt-10 grid gap-5 md:grid-cols-3">
            {FEATURES.map(({ title, description, points, Icon, iconClass }) => (
              <article
                key={title}
                className="group flex flex-col rounded-2xl border border-slate-200 bg-white p-6 shadow-sm transition-all duration-200 hover:-translate-y-0.5 hover:border-indigo-200 hover:shadow-lg hover:shadow-indigo-900/5"
              >
                <span
                  className={`grid h-11 w-11 place-items-center rounded-xl ring-1 transition-transform duration-200 group-hover:scale-105 ${iconClass}`}
                >
                  <Icon className="h-5 w-5" aria-hidden="true" />
                </span>
                <h3 className="mt-4 text-lg font-bold text-slate-900">{title}</h3>
                <p className="mt-2 flex-1 text-sm leading-relaxed text-slate-600">{description}</p>
                <ul className="mt-4 flex flex-wrap gap-1.5 border-t border-slate-100 pt-4">
                  {points.map((point) => (
                    <li
                      key={point}
                      className="rounded-full bg-slate-50 px-2.5 py-1 text-[11px] font-medium text-slate-600 ring-1 ring-slate-200/70"
                    >
                      {point}
                    </li>
                  ))}
                </ul>
              </article>
            ))}
          </div>
        </div>
      </section>

      {/* ---------------- How it works ---------------- */}
      <section id="how-it-works" className="scroll-mt-20 border-y border-slate-200 bg-white">
        <div className="mx-auto w-full max-w-6xl px-5 py-16 sm:px-6 lg:py-20">
          <div className="flex flex-col items-start justify-between gap-10 lg:flex-row lg:items-center">
            <div className="max-w-md">
              <p className="text-xs font-semibold uppercase tracking-widest text-indigo-600">
                How it works
              </p>
              <h2 className="mt-2 text-2xl font-bold tracking-tight text-slate-900 sm:text-3xl">
                From scattered notes to clear answers in three steps
              </h2>
              <p className="mt-3 text-sm leading-relaxed text-slate-600">
                No folders to organise and no login. Your files and chat stay tied to this browser.
              </p>
            </div>

            <ol className="grid w-full gap-4 sm:grid-cols-3 lg:max-w-2xl">
              {STEPS.map((step) => (
                <li
                  key={step.number}
                  className="relative rounded-2xl bg-slate-50 p-5 ring-1 ring-slate-200"
                >
                  <span className="grid h-8 w-8 place-items-center rounded-full bg-indigo-600 text-sm font-bold text-white shadow-sm shadow-indigo-600/30">
                    {step.number}
                  </span>
                  <p className="mt-3 text-sm font-semibold text-slate-900">{step.title}</p>
                  <p className="mt-1 text-xs leading-relaxed text-slate-600">{step.text}</p>
                </li>
              ))}
            </ol>
          </div>
        </div>
      </section>

      {/* ---------------- Final call to action ---------------- */}
      <section className="mx-auto w-full max-w-6xl px-5 py-16 sm:px-6 lg:py-20">
        <div className="relative overflow-hidden rounded-3xl bg-gradient-to-br from-indigo-600 via-indigo-600 to-violet-600 px-6 py-12 text-center shadow-xl shadow-indigo-600/20 sm:px-12 lg:py-16">
          <div
            aria-hidden="true"
            className="pointer-events-none absolute -right-16 -top-16 h-56 w-56 rounded-full bg-white/10 blur-2xl"
          />
          <div
            aria-hidden="true"
            className="pointer-events-none absolute -bottom-20 -left-10 h-56 w-56 rounded-full bg-sky-300/20 blur-2xl"
          />
          <h2 className="relative text-2xl font-bold tracking-tight text-white sm:text-3xl">
            Ready for your next study session?
          </h2>
          <p className="relative mx-auto mt-3 max-w-lg text-base leading-relaxed text-indigo-100">
            Start with any question, or upload a chapter of your notes and ask about it.
          </p>
          <Link
            to="/chat"
            onPointerEnter={preloadChatPage}
            onFocus={preloadChatPage}
            className={`relative mt-7 inline-flex items-center gap-2 rounded-xl bg-white px-7 py-3.5 text-base font-semibold text-indigo-700 shadow-lg transition-all hover:-translate-y-0.5 hover:bg-indigo-50 focus-visible:ring-white focus-visible:ring-offset-indigo-600 ${ctaFocus}`}
          >
            Start Studying
            <ArrowRight className="h-5 w-5" aria-hidden="true" />
          </Link>
          <p className="relative mx-auto mt-5 inline-flex items-center gap-1.5 text-xs font-medium text-indigo-100">
            <Lock className="h-3.5 w-3.5" aria-hidden="true" />
            Free to try · No account · Delete your files anytime
          </p>
        </div>
      </section>

      </main>

      {/* ---------------- Footer ---------------- */}
      <footer className="border-t border-slate-200 bg-white">
        <div className="mx-auto flex w-full max-w-6xl flex-col gap-4 px-5 py-8 text-xs leading-relaxed text-slate-500 sm:px-6 md:flex-row md:items-start md:justify-between">
          <div className="space-y-1.5">
            <p className="inline-flex items-center gap-1.5 font-semibold text-slate-700">
              <GraduationCap className="h-4 w-4 text-indigo-600" aria-hidden="true" />
              RAG Study Assistant
            </p>
            <p className="text-slate-500">Study answers grounded in your own notes.</p>
          </div>
          <p className="flex max-w-2xl items-start gap-1.5">
            <ShieldCheck className="mt-0.5 h-3.5 w-3.5 shrink-0 text-emerald-500" aria-hidden="true" />
            <span>
              No login. Files and chats are tied to a random session id in this browser. To answer
              your question, relevant text from your notes is sent to Groq (AI). Scanned images and
              handwriting are not read.
            </span>
          </p>
        </div>
      </footer>
    </div>
  );
}
