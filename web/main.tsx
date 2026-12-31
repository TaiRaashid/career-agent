import { useState, useRef, useEffect } from "react";
import { createRoot } from "react-dom/client";
import {
  ArrowRight,
  ArrowLeft,
  ArrowUpRight,
  Bookmark,
  BriefcaseBusiness,
  ChevronRight,
  Compass,
  FileText,
  FolderSearch,
  LockKeyhole,
  Monitor,
  Search,
  ShieldCheck,
  SlidersHorizontal,
  Sparkles,
  Upload,
  ScanLine,
  Trash2,
  TriangleAlert,
  X,
} from "lucide-react";
import "./style.css";

type Job = {
  job_id: string;
  title: string;
  company: string;
  location: string | null;
  source: string;
  source_url?: string;
  application_url?: string;
  attribution?: string;
  description?: string;
};
type Finding = {
  requirement: { text: string; priority: string };
  relation: string;
  evidence: { body: string }[];
  question: string;
  explanation: string;
  review: string[];
  model_proposal: string;
};
type Report = {
  findings: Finding[];
  warnings: string[];
  calls: { valid: boolean }[];
};
type Status = { model: string; indexed: number; cloud: Record<string, string> };
type Preview = {
  preview: unknown[];
  token: string;
  model: string;
  provider: string;
};
type Page = "Fit check" | "Find jobs" | "Shortlist" | "Settings";
const nav = [
  ["Fit check", ScanLine],
  ["Find jobs", Compass],
  ["Shortlist", Bookmark],
  ["Settings", SlidersHorizontal],
] as const;
const sample = [
  "Python required.\nPostgreSQL required.\nReliable background processing required.\nAWS preferred.",
  "Built a Python API to track library loans.\nWrote PostgreSQL queries for overdue books.\nImplemented SQLite offline queues for a desktop client.",
];
const labels: Record<string, string> = {
  direct: "Supported",
  partial: "Partial evidence",
  transferable: "Related experience",
  missing: "No evidence found",
  review: "Check manually",
  contradicted: "Conflicting evidence",
};
async function api<T>(route: string, input?: object): Promise<T> {
  const raw = input instanceof File;
  const response = await fetch(
    "/api/" + route,
    input
      ? {
          method: "POST",
          headers: {
            "X-CareerAgent": "1",
            ...(raw
              ? {
                  "X-Document": input.name.toLowerCase().endsWith(".pdf")
                    ? "file.pdf"
                    : "file.docx",
                }
              : { "Content-Type": "application/json" }),
          },
          body: raw ? input : JSON.stringify(input),
        }
      : {},
  );
  if (!response.ok)
    throw Error(
      (await response.json().catch(() => null))?.detail ||
        "Could not complete the request. Check the local server.",
    );
  return response.json();
}
function Landscape() {
  return (
    <svg viewBox="0 0 240 132" aria-hidden="true" className="land">
      <circle cx="168" cy="50" r="25" fill="#cbe985" />
      <path fill="#3f7468" d="M0 66 Q60 104 138 72 T240 49 V132 H0Z" />
      <path fill="#2d6057" d="M0 35 Q50 35 142 84 T240 84 V132H0Z" />
      <path fill="#214f46" d="M0 100 Q94 120 165 87 T240 71 V132H0Z" />
      <path
        d="M75 132 Q70 110 150 99 Q190 93 146 86 L135 83 Q190 89 161 98 Q101 114 111 132Z"
        fill="#87b59a"
      />
      <g stroke="#92b4a1" strokeWidth="1.4" fill="none">
        <path d="M65 24q4 -1 7 3q1 -5 7 -5M87 14q3 0 5 2q2 -3 5 -3" />
      </g>
    </svg>
  );
}
function Findings({ report, back }: { report: Report; back: () => void }) {
  const { findings, calls } = report;
  const need = findings.filter((f) => f.requirement.priority === "mandatory"),
    gaps = need.filter((f) => f.relation !== "direct"),
    direct = findings.filter((f) => f.relation === "direct");
  return (
    <>
      <button className="link" onClick={back}>
        <ArrowLeft /> Edit inputs
      </button>
      <h1>Fit review</h1>
      <p>
        {calls.length
          ? calls.every((c) => c.valid)
            ? "Model review and local evidence checks"
            : "Some model calls failed. Review the local checks below."
          : "Local evidence check"}{" "}
        · {findings.length} passages reviewed
      </p>
      <div className="panel summary">
        <strong>
          {!findings.length
            ? "No clear requirements found"
            : need.length
              ? need.length -
                gaps.length +
                " of " +
                need.length +
                " required items supported"
              : direct.length + " supported passages"}
        </strong>
        {gaps.length ? (
          <>
            <p>Check this requirement first</p>
            <b>{gaps[0].requirement.text}</b>
            <p>
              Add a specific example if you have one. An absent match leaves
              your experience unconfirmed.
            </p>
          </>
        ) : (
          <p>
            {need.length
              ? "Lead with the examples below. Check any preferred skills separately."
              : "Review the original wording for mandatory requirements or paste shorter, explicit lines."}
          </p>
        )}
      </div>
      <p>
        These checks use only the text you supplied. Confirm eligibility and
        proficiency yourself.
      </p>
      {findings.map((f, i) => (
        <article key={i} className="panel result">
          <div className="bar">
            <span className={f.relation === "direct" ? "tag" : "tag amber"}>
              {labels[f.relation]}
            </span>
            <small>
              {f.requirement.priority === "unspecified"
                ? "Priority unclear"
                : f.requirement.priority}
            </small>
          </div>
          <h3>{f.requirement.text}</h3>
          {f.evidence.map((e, j) => (
            <blockquote key={j}>{e.body}</blockquote>
          ))}
          <p>{f.explanation}</p>
          <details>
            <summary>Interview preparation</summary>
            <p>{f.question}</p>
          </details>
          {f.model_proposal && (
            <details>
              <summary>Model suggestion before checks</summary>
              <p>{f.model_proposal}</p>
              {f.review.map((r, j) => (
                <p key={j}>{r}</p>
              ))}
            </details>
          )}
        </article>
      ))}
      {report.warnings.length > 0 && (
        <details>
          <summary>Review notes</summary>
          {report.warnings.map((r, i) => (
            <p key={i}>{r}</p>
          ))}
        </details>
      )}
    </>
  );
}
function App() {
  const [page, setPage] = useState<Page>("Fit check"),
    [status, setStatus] = useState<Status>(),
    [posting, post] = useState(""),
    [experience, write] = useState(""),
    [report, setReport] = useState<Report>(),
    [error, fail] = useState(""),
    [busy, setBusy] = useState(""),
    [model, choose] = useState("rules"),
    [preview, setPreview] = useState<Preview>(),
    [sampleMode, example] = useState(false);
  const [query, q] = useState(""),
    [location, loc] = useState(""),
    [jobs, results] = useState<Job[]>([]),
    [next, more] = useState<number | null>(null),
    [saved, save] = useState<Job[]>([]),
    [selected, select] = useState<Job>(),
    [searched, searchDone] = useState(false);
  const file = useRef<HTMLInputElement>(null);
  useEffect(() => {
    api<Status>("status")
      .then(setStatus)
      .catch(() =>
        fail("Could not read the local index. You can still paste a posting."),
      );
  }, []);
  async function run(label: string, fn: () => Promise<void>) {
    if (busy) return;
    setBusy(label);
    fail("");
    try {
      await fn();
    } catch (e) {
      fail(e instanceof Error ? e.message : "Please try again.");
    } finally {
      setBusy("");
    }
  }
  function go(p: Page) {
    setPreview(undefined);
    setPage(p);
    select(undefined);
    fail("");
    window.scrollTo(0, 0);
  }
  function reset() {
    post("");
    write("");
    example(false);
    setReport(undefined);
    choose("rules");
    setPreview(undefined);
    fail("");
  }
  function find(offset = 0) {
    run("Searching", async () => {
      const data = await api<{ jobs: Job[]; next_offset: number | null }>(
        "jobs",
        { query, location, offset },
      );
      results(offset ? [...jobs, ...data.jobs] : data.jobs);
      more(data.next_offset);
      searchDone(true);
    });
  }
  function open(j: Job) {
    run("Opening", async () => {
      select(
        await api<Job>("detail?job_id=" + encodeURIComponent(j.job_id), {}),
      );
      window.scrollTo(0, 0);
    });
  }
  function bookmark(j: Job) {
    const active = saved.some((s) => s.job_id === j.job_id);
    return (
      <button
        className={"iconbtn " + (active ? "active" : "")}
        aria-label={active ? "Remove from shortlist" : "Add to shortlist"}
        aria-pressed={active}
        onClick={() =>
          save(
            active ? saved.filter((s) => s.job_id !== j.job_id) : [...saved, j],
          )
        }
      >
        <Bookmark />
      </button>
    );
  }
  const cloud = !!status?.cloud[model];
  function analyze(approval?: string) {
    run(
      approval ? "Sending approved requests" : "Checking evidence",
      async () => {
        setPreview(undefined);
        const result = await api<Report | Preview>("check", {
          description: posting,
          experience,
          model,
          approval,
        });
        if ("preview" in result) setPreview(result);
        else setReport(result);
        window.scrollTo(0, 0);
      },
    );
  }
  const picker = (
    <label className="engine">
      Review with
      <select
        disabled={!!busy}
        value={model}
        onChange={(e) => choose(e.target.value)}
      >
        <option value="rules">Local rules</option>
        {status && (
          <option value={status.model}>Ollama · {status.model}</option>
        )}
        {Object.entries(status?.cloud || {}).map(([id, provider]) => (
          <option key={id} value={id}>
            {provider === "google" ? "Gemini" : "Groq"} · {id}
          </option>
        ))}
      </select>
    </label>
  );
  const link = selected?.application_url || selected?.source_url;
  return (
    <>
      <aside>
        <div className="brand">
          <svg viewBox="0 0 36 36" width="34" aria-hidden="true">
            <path
              fill="#d0f08f"
              d="M2 30 16 4h7L9 30zm12 0 10-18 10 18h-8l-2-5-3 5z"
            />
          </svg>
          CareerAgent
        </div>
        <nav>
          {nav.map(([name, Icon]) => (
            <button
              disabled={!!busy}
              key={name}
              className={page === name ? "current" : ""}
              onClick={() => go(name)}
            >
              <Icon />
              {name}
              {name === "Shortlist" && saved.length > 0 && (
                <span>{saved.length}</span>
              )}
            </button>
          ))}
        </nav>
        <div className="foot">
          <Landscape />
          <div>
            <Monitor /> Local workspace
          </div>
        </div>
      </aside>
      <main>
        <header>
          <span>
            Workspace <ChevronRight /> <b>{page}</b>
          </span>
          <span className="private">
            <ShieldCheck /> {cloud ? "Cloud review selected" : "Local only"}
          </span>
        </header>
        <section>
          {error && (
            <div className="error" role="alert">
              <TriangleAlert />
              {error}
              <button onClick={() => fail("")} aria-label="Dismiss">
                <X />
              </button>
            </div>
          )}
          {page === "Fit check" &&
            (preview ? (
              <>
                <button className="link" onClick={() => setPreview(undefined)}>
                  <ArrowLeft /> Back to edit
                </button>
                <h1>Review before sending</h1>
                <p>
                  {preview.provider} · {preview.model} ·{" "}
                  {preview.preview.length} requests for requirement extraction
                  and evidence assessment
                </p>
                <p className="notice">
                  Check both requests for personal details. Automatic redaction
                  can miss sensitive text. Edit your inputs to remove anything
                  private. Your provider’s data policies and usage charges may
                  apply.
                </p>
                {preview.preview.map((body, i) => (
                  <div className="panel result" key={i}>
                    <h3>Request {i + 1}</h3>
                    <pre>{JSON.stringify(body, null, 2)}</pre>
                  </div>
                ))}
                <div className="bar action">
                  <button
                    className="outline"
                    onClick={() => setPreview(undefined)}
                  >
                    Cancel
                  </button>
                  <button
                    className="primary"
                    onClick={() => analyze(preview.token)}
                  >
                    Approve and send once <ArrowRight />
                  </button>
                </div>
              </>
            ) : report ? (
              <Findings report={report} back={() => setReport(undefined)} />
            ) : (
              <>
                <div className="bar heading">
                  <div>
                    <h1>Check your fit</h1>
                    <p>
                      Compare a job posting with your experience and see what to
                      highlight.
                    </p>
                  </div>
                  {posting || experience ? (
                    <button
                      disabled={!!busy}
                      className="outline"
                      onClick={reset}
                    >
                      <Trash2 />
                      Clear inputs
                    </button>
                  ) : (
                    <button
                      className="outline"
                      onClick={() => {
                        post(sample[0]);
                        write(sample[1]);
                        example(true);
                        fail("");
                      }}
                    >
                      <Sparkles />
                      Try an example
                    </button>
                  )}
                </div>
                {sampleMode && (
                  <p className="notice">
                    Fictional example · Edit either field or clear both to start
                    fresh.
                  </p>
                )}
                <form
                  onSubmit={(e) => {
                    e.preventDefault();
                    if (!posting.trim() || !experience.trim()) {
                      fail(
                        "Add both a job description and your experience to continue.",
                      );
                      return;
                    }
                    analyze();
                  }}
                >
                  <div className="cards">
                    {[true, false].map((job) => {
                      const content = job ? posting : experience;
                      return (
                        <div className="panel editor" key={String(job)}>
                          <div className="row">
                            <span className={job ? "badge" : "badge purple"}>
                              {job ? <BriefcaseBusiness /> : <FileText />}
                            </span>
                            <label htmlFor={job ? "job" : "experience"}>
                              {job ? "Job description" : "Your experience"}
                            </label>
                          </div>
                          <textarea
                            spellCheck={false}
                            disabled={!!busy}
                            id={job ? "job" : "experience"}
                            value={content}
                            maxLength={job ? 30000 : 20000}
                            onChange={(e) => {
                              (job ? post : write)(e.target.value);
                              example(false);
                            }}
                            placeholder={
                              job
                                ? "Paste the job description here, including requirements and responsibilities…"
                                : "Paste your resume, project highlights, or work experience here…"
                            }
                          />
                          <div className="bar tools">
                            <button
                              type="button"
                              className="link"
                              disabled={!!busy}
                              onClick={() =>
                                job ? go("Find jobs") : file.current?.click()
                              }
                            >
                              {job ? (
                                <>
                                  <FolderSearch />
                                  Browse jobs
                                </>
                              ) : (
                                <>
                                  <Upload />
                                  Upload resume
                                </>
                              )}
                            </button>
                            <small>
                              {content
                                ? content.length + " characters"
                                : job
                                  ? ""
                                  : "PDF or DOCX"}
                            </small>
                          </div>
                        </div>
                      );
                    })}
                  </div>
                  <input
                    type="file"
                    hidden
                    ref={file}
                    accept=".pdf,.docx"
                    onChange={(e) => {
                      const f = e.target.files?.[0];
                      e.target.value = "";
                      if (f)
                        run("Reading resume", async () => {
                          if (f.size > 5000000)
                            throw Error("Use a resume under 5 MB.");
                          write(
                            (await api<{ text: string }>("document", f)).text,
                          );
                          example(false);
                        });
                    }}
                  />
                  <div className="bar action">
                    {picker}
                    <button className="primary" disabled={!!busy}>
                      {busy || (cloud ? "Preview requests" : "Analyze fit")}
                      <ArrowRight />
                    </button>
                  </div>
                  {cloud ? (
                    <p className="notice">
                      You’ll review the exact requests before anything goes to
                      the provider.
                    </p>
                  ) : (
                    model !== "rules" && (
                      <p className="notice">
                        Sends selected passages to{" "}
                        {status?.model || "your configured model"} through local
                        Ollama. This can take a minute or more.
                      </p>
                    )
                  )}
                </form>
                <p className="note">
                  <LockKeyhole />
                  {cloud
                    ? "Only approved requests are sent. Refreshing clears this tab, not provider records."
                    : "Your text stays on this device. Clear inputs or refresh to start over."}
                </p>
              </>
            ))}
          {page === "Settings" && (
            <>
              <h1>Settings</h1>
              <p>Model selection and privacy</p>
              <div className="panel result">
                <h3>Local Ollama model</h3>
                <code>{status?.model || "Unavailable"}</code>
                <p>
                  To change models, set CAREER_AGENT_MODEL to an installed local
                  tag in your .env file and restart with the environment loaded.
                  Check model support before using personal information.
                </p>
                {picker}
              </div>
              <div className="panel result">
                <h3>Privacy and storage</h3>
                <p>
                  The job index lives on disk. Your shortlist, resume text and
                  results last until you refresh or close this tab. This
                  interface starts with local rules. To enable optional cloud
                  review, add GROQ_API_KEY or GEMINI_API_KEY to your private
                  .env file and launch with the command below. Keys stay in the
                  local Python process. Each cloud analysis needs a new
                  approval.
                </p>
                <pre>
                  uv run --locked --extra web --env-file .env career-ui
                  --allow-cloud
                </pre>
                <button
                  className="outline"
                  onClick={() => {
                    save([]);
                    results([]);
                    q("");
                    loc("");
                    searchDone(false);
                    reset();
                    go("Fit check");
                  }}
                >
                  Clear session
                </button>
              </div>
            </>
          )}
          {(page === "Find jobs" || page === "Shortlist") &&
            (selected ? (
              <>
                <button
                  className="link"
                  disabled={!!busy}
                  onClick={() => select(undefined)}
                >
                  <ArrowLeft />
                  Back
                </button>
                <h1>{selected.title}</h1>
                <p>
                  {selected.company} · {selected.location}
                </p>
                <div className="row">
                  <button
                    className="primary"
                    disabled={!selected.description || !!busy}
                    onClick={() => {
                      post(selected.description || "");
                      example(false);
                      setReport(undefined);
                      go("Fit check");
                    }}
                  >
                    Use in fit check <ArrowRight />
                  </button>
                  {bookmark(selected)}
                  {link && /^https?:\/\//i.test(link) && (
                    <a href={link} target="_blank" rel="noreferrer">
                      Open posting <ArrowUpRight />
                    </a>
                  )}
                </div>
                <p>
                  {selected.attribution || selected.source} · Confirm
                  availability with the employer.
                </p>
                <div className="panel result body">
                  {selected.description || "No description in the local index."}
                </div>
              </>
            ) : (
              <>
                <h1>{page}</h1>
                <p>
                  {page === "Find jobs"
                    ? status
                      ? status.indexed.toLocaleString() +
                        (status.indexed === 1 ? " opening" : " openings") +
                        " in your local index. Check the original listing before applying."
                      : "Search your local index."
                    : "Saved for this tab only. Refreshing clears this list."}
                </p>
                {page === "Find jobs" && (
                  <form
                    className="row filters"
                    onSubmit={(e) => {
                      e.preventDefault();
                      find();
                    }}
                  >
                    <input
                      aria-label="Job search"
                      placeholder="Job title or skill"
                      maxLength={150}
                      value={query}
                      onChange={(e) => {
                        q(e.target.value);
                        searchDone(false);
                      }}
                    />
                    <input
                      aria-label="Location"
                      placeholder="Location"
                      maxLength={100}
                      value={location}
                      onChange={(e) => {
                        loc(e.target.value);
                        searchDone(false);
                      }}
                    />
                    <button className="primary" disabled={!!busy}>
                      <Search />
                      Search
                    </button>
                  </form>
                )}
                {page === "Find jobs" && status?.indexed === 0 ? (
                  <div className="panel result">
                    <h3>Build your job index</h3>
                    <p>
                      Run this in a second terminal from the project folder to
                      fetch configured public sources, then refresh this page.
                    </p>
                    <code>uv run --locked --extra web career-ingest</code>
                  </div>
                ) : page === "Find jobs" && !searched ? (
                  <p>Leave the filters blank to browse all indexed roles.</p>
                ) : (
                  <>
                    {(page === "Shortlist" ? saved : jobs).map((j) => (
                      <div className="panel listing bar" key={j.job_id}>
                        <button
                          className="job"
                          disabled={!!busy}
                          onClick={() => open(j)}
                        >
                          <b>{j.title}</b>
                          <span>
                            {j.company} · {j.location || "Location unspecified"}{" "}
                            · {j.attribution || j.source}
                          </span>
                        </button>
                        {bookmark(j)}
                      </div>
                    ))}
                    {page === "Find jobs" &&
                      (next !== null ? (
                        <button
                          className="outline"
                          disabled={!!busy}
                          onClick={() => find(next)}
                        >
                          Show more
                        </button>
                      ) : (
                        !jobs.length && (
                          <p>
                            No matches. Try a shorter keyword or remove the
                            location.
                          </p>
                        )
                      ))}
                    {page === "Shortlist" && !saved.length && (
                      <div className="panel result">
                        <p>
                          Bookmark a job to come back to it during this session.
                        </p>
                        <button
                          className="link"
                          onClick={() => go("Find jobs")}
                        >
                          Find jobs <ArrowRight />
                        </button>
                      </div>
                    )}
                  </>
                )}
                {busy && <p role="status">{busy}…</p>}
              </>
            ))}
        </section>
      </main>
    </>
  );
}
createRoot(document.getElementById("root")!).render(<App />);
