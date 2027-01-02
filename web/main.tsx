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
  requirement: {
    text: string;
    priority: string;
    section: string;
    source_line: number;
    operator: string;
  };
  relation: string;
  evidence: { body: string; section: string; eid: string }[];
  question: string;
  explanation: string;
  review: string[];
  model_proposal: string;
};
type Report = {
  structure: {
    truncated: boolean;
    passages: { section: string; source_line: number; text: string }[];
  };
  findings: Finding[];
  warnings: string[];
  calls: { valid: boolean }[];
};
type Profile = {
  skills: string[];
  roles: string[];
  locations: string[];
  level: string;
};
type Draft = Record<keyof Profile, string>;
type Mapping = {
  links: {
    requirement: string;
    section: string;
    priority: string;
    relation: string;
    evidence: string | null;
    source: string | null;
    reference: string | null;
  }[];
  similarity: number | null;
  truncated: boolean;
};
type Picks = {
  mapping: Record<string, Mapping>;
  method: string;
  last_seen: Record<string, string>;
  evaluated: number;
  matches: {
    job: Job & { retrieved_at: string };
    matched_skills: string[];
    location_status: string;
    missing_requirements: string[];
  }[];
};
type Status = {
  last_success?: string;
  failed: number;
  model: string;
  indexed: number;
  cloud: Record<string, string>;
};
type Preview = {
  preview: unknown[];
  token: string;
  model: string;
  provider: string;
};
type Page = "For you" | "Fit check" | "Find jobs" | "Shortlist" | "Settings";
const nav = [
  ["For you", Sparkles],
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
  direct: "Demonstrated",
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
function EvidenceMap({ info }: { info: Mapping }) {
  const strongest = info.links.find(
    (x) =>
      x.evidence && ["direct", "partial", "transferable"].includes(x.relation),
  );
  const gap = info.links.find(
    (x) => x.priority === "mandatory" && x.relation !== "direct",
  );
  return (
    <div className="evidenceMap">
      {strongest && (
        <>
          <small>
            {labels[strongest.relation]} · {strongest.section}
          </small>
          <p>{strongest.requirement}</p>
          <blockquote>
            <small>
              Resume · {strongest.source} · {strongest.reference}
            </small>
            <br />
            {strongest.evidence}
          </blockquote>
        </>
      )}
      {gap && (
        <p>
          <b>Verify this requirement</b> · {gap.requirement}
        </p>
      )}
      {!strongest && !gap && (
        <p>Shared terms only. Check the posting for specific duties.</p>
      )}
      {info.truncated && <p>Long posting shortened. Check the original.</p>}
    </div>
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
              : direct.length +
                " demonstrated · " +
                (findings.length - direct.length) +
                " to review"}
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
              : "No must-have criteria were identified. Check the duties below against your project experience."}
          </p>
        )}
      </div>
      <p>
        These are text matches. Confirm proficiency and eligibility yourself.
      </p>
      <details className="panel result">
        <summary>
          How the posting was read · {report.structure.passages.length} passages
        </summary>
        {Array.from(
          new Set(report.structure.passages.map((p) => p.section)),
        ).map((section) => (
          <div key={section}>
            <h3 className="category">
              {section}{" "}
              {["company", "benefits"].includes(section)
                ? " · excluded from fit"
                : ""}
            </h3>
            {report.structure.passages
              .filter((p) => p.section === section)
              .map((p, i) => (
                <p key={i}>
                  Line {p.source_line} · {p.text}
                </p>
              ))}
          </div>
        ))}
      </details>
      {findings.map((f, i) => (
        <article key={i} className="panel result">
          <div className="bar">
            <span className={f.relation === "direct" ? "tag" : "tag amber"}>
              {labels[f.relation]}
            </span>
            <small>
              {f.requirement.priority === "unspecified"
                ? "Other criteria"
                : f.requirement.priority}
            </small>
          </div>
          <small>
            Posting · {f.requirement.section} · line {f.requirement.source_line}
            {f.requirement.operator === "any" ? " · alternatives accepted" : ""}
          </small>
          <h3>{f.requirement.text}</h3>
          {f.evidence.map((e, j) => (
            <blockquote key={j}>
              <small>
                Resume · {e.section} · {e.eid}
              </small>
              <br />
              {e.body}
            </blockquote>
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
  const [page, setPage] = useState<Page>("For you"),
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
  const [draft, setDraft] = useState<Draft>(),
    [picks, setPicks] = useState<Picks>();
  useEffect(() => {
    setDraft(undefined);
    setPicks(undefined);
    setReport(undefined);
  }, [experience]);
  const [vectors, setVectors] = useState(false),
    [rankModel, setRankModel] = useState("rules"),
    [consent, setConsent] = useState<Preview>();
  useEffect(() => {
    setConsent(undefined);
    setPicks(undefined);
  }, [draft, rankModel, vectors]);
  function getMatches(token?: string) {
    if (!draft) return;
    run(token ? "Comparing openings" : "Matching jobs", async () => {
      setConsent(undefined);
      const split = (s: string) =>
        s
          .split(",")
          .map((x) => x.trim())
          .filter(Boolean);
      const result = await api<Picks | Preview>("shortlist", {
        experience,
        skills: split(draft.skills),
        roles: split(draft.roles),
        locations: split(draft.locations),
        level: draft.level,
        vectors,
        model: rankModel,
        approval: token,
      });
      if ("preview" in result) {
        setConsent(result);
        setPicks(undefined);
      } else setPicks(result);
    });
  }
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
    setConsent(undefined);
    setPage(p);
    select(undefined);
    fail("");
    window.scrollTo(0, 0);
  }
  function reset() {
    setPicks(undefined);
    setDraft(undefined);
    post("");
    write("");
    example(false);
    setReport(undefined);
    setRankModel("rules");
    setVectors(false);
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
                  if (f.size > 5000000) throw Error("Use a resume under 5 MB.");
                  write((await api<{ text: string }>("document", f)).text);
                  example(false);
                });
            }}
          />
          {page === "For you" && (
            <>
              <div className="bar heading">
                <div>
                  <h1>Find your next role</h1>
                  <p>
                    Start with your resume. Review your preferences, then
                    compare up to three openings.
                  </p>
                </div>
                {experience && (
                  <button className="outline" disabled={!!busy} onClick={reset}>
                    <Trash2 />
                    Clear inputs
                  </button>
                )}
              </div>
              {!draft ? (
                <>
                  <div className="panel editor">
                    <div className="row">
                      <span className="badge">
                        <FileText />
                      </span>
                      <label htmlFor="resume">Your resume</label>
                    </div>
                    <textarea
                      id="resume"
                      disabled={!!busy}
                      maxLength={20000}
                      value={experience}
                      onChange={(e) => {
                        write(e.target.value);
                        example(false);
                      }}
                      placeholder="Paste your resume or a few project bullets. Include what you built and which tools you used."
                    />
                    <div className="bar tools">
                      <button
                        className="link"
                        disabled={!!busy}
                        onClick={() => file.current?.click()}
                      >
                        <Upload />
                        Upload resume
                      </button>
                      <small>PDF or DOCX · 5 MB max</small>
                    </div>
                  </div>
                  <div className="bar action">
                    <button
                      className="link"
                      onClick={() => go("Fit check")}
                      disabled={!!busy}
                    >
                      Already have a posting? <ArrowRight />
                    </button>
                    <button
                      className="primary"
                      disabled={!!busy || !experience.trim()}
                      onClick={() =>
                        run("Reading resume", async () => {
                          const data = await api<Profile>("profile", {
                            experience,
                          });
                          setDraft({
                            skills: data.skills.join(", "),
                            roles: data.roles.join(", "),
                            locations: data.locations.join(", "),
                            level: data.level,
                          });
                        })
                      }
                    >
                      {busy || "Review profile"} <ArrowRight />
                    </button>
                  </div>
                  <p className="note">
                    <LockKeyhole />
                    Resume matching runs locally. This step uses no AI credits.
                  </p>
                </>
              ) : (
                <>
                  <div className="panel result">
                    <div className="bar">
                      <h3>Search preferences</h3>
                      <button
                        className="link"
                        disabled={!!busy}
                        onClick={() => {
                          setDraft(undefined);
                          setPicks(undefined);
                        }}
                      >
                        Edit resume
                      </button>
                    </div>
                    <p>
                      Correct any missed skills. Use commas for multiple values.
                      Only the original resume is cited in fit checks.
                    </p>
                    <div className="prefgrid">
                      {(["skills", "roles", "locations"] as const).map((k) => (
                        <label key={k}>
                          {
                            {
                              skills: "Skills",
                              roles: "Target roles",
                              locations: "Locations",
                            }[k]
                          }
                          <input
                            disabled={!!busy}
                            value={draft[k]}
                            placeholder={
                              {
                                skills: "Python, React",
                                roles: "Backend engineer",
                                locations: "India, Bengaluru",
                              }[k]
                            }
                            onChange={(e) => {
                              setDraft({ ...draft, [k]: e.target.value });
                              setPicks(undefined);
                            }}
                          />
                        </label>
                      ))}
                      <label>
                        Career level
                        <select
                          disabled={!!busy}
                          value={draft.level}
                          onChange={(e) => {
                            setDraft({ ...draft, level: e.target.value });
                            setPicks(undefined);
                          }}
                        >
                          <option value="any">Any level</option>
                          <option value="intern">Internship</option>
                          <option value="entry">Entry level</option>
                          <option value="experienced">Experienced</option>
                        </select>
                      </label>
                    </div>
                    <details className="ranking">
                      <summary>
                        Ranking options ·{" "}
                        {rankModel === "rules" ? "Local rules" : rankModel}
                        {vectors ? " + MiniLM" : ""}
                      </summary>
                      <p>
                        First we compare requirements with your resume. A model
                        can optionally reorder the top three. It cannot add jobs
                        or change eligibility.
                      </p>
                      <label className="engine">
                        <input
                          type="checkbox"
                          disabled={!!busy}
                          checked={vectors}
                          onChange={(e) => setVectors(e.target.checked)}
                        />
                        Use local MiniLM similarity
                      </label>
                      <label className="engine">
                        Final order
                        <select
                          disabled={!!busy}
                          value={rankModel}
                          onChange={(e) => setRankModel(e.target.value)}
                        >
                          <option value="rules">Local rules</option>
                          {status && (
                            <option value={status.model}>
                              Ollama · {status.model}
                            </option>
                          )}
                          {Object.entries(status?.cloud || {}).map(
                            ([id, provider]) => (
                              <option key={id} value={id}>
                                {provider} · {id}
                              </option>
                            ),
                          )}
                        </select>
                      </label>
                      {rankModel !== "rules" && (
                        <p>
                          {status?.cloud[rankModel]
                            ? "Review the outgoing excerpts before sending."
                            : "Sends selected excerpts to your local Ollama instance."}
                        </p>
                      )}
                    </details>
                    <div className="bar action">
                      <small>
                        Local index · {status?.indexed.toLocaleString() ?? "—"}{" "}
                        openings
                      </small>
                      <button
                        className="primary"
                        disabled={!!busy || !draft.skills.trim()}
                        onClick={() => getMatches()}
                      >
                        {busy ||
                          (status?.cloud[rankModel]
                            ? "Preview comparison"
                            : "Find jobs for me")}
                        <ArrowRight />
                      </button>
                    </div>
                    {!draft.skills.trim() && (
                      <p>Add at least one skill to match against the index.</p>
                    )}
                  </div>
                  {consent && (
                    <div className="panel result">
                      <h3>Review this comparison</h3>
                      <p>
                        {consent.provider} · {consent.model} · one request.
                        Inspect the text for private details. Redaction may miss
                        information. Provider terms and charges may apply.
                      </p>
                      <pre>{JSON.stringify(consent.preview[0], null, 2)}</pre>
                      <div className="bar">
                        <button
                          className="outline"
                          onClick={() => setConsent(undefined)}
                        >
                          Cancel
                        </button>
                        <button
                          className="primary"
                          onClick={() => getMatches(consent.token)}
                        >
                          Approve and send once
                        </button>
                      </div>
                    </div>
                  )}
                  {picks && (
                    <div aria-live="polite">
                      <h2>
                        {picks.matches.length
                          ? "Your top matches"
                          : "No matching openings"}
                      </h2>
                      <p>
                        {picks.evaluated} postings evaluated locally ·{" "}
                        {picks.method}.{" "}
                        {picks.matches.length
                          ? "Confirm the evidence and any eligibility conditions."
                          : "Check your skills or widen your role and location preferences."}
                      </p>
                      {picks.matches.map((m) => (
                        <article className="panel result" key={m.job.job_id}>
                          <div className="bar">
                            <strong>{m.job.company}</strong>
                            {bookmark(m.job)}
                          </div>
                          <h3>{m.job.title}</h3>
                          <p>
                            {m.job.location || "Location unspecified"} ·{" "}
                            {m.location_status}
                          </p>
                          <p>
                            <b>Shared skills</b> · {m.matched_skills.join(", ")}
                          </p>
                          <EvidenceMap info={picks.mapping[m.job.job_id]} />
                          {m.missing_requirements.length > 0 && (
                            <p className="notice">
                              Check before applying ·{" "}
                              {m.missing_requirements.join(" · ")}
                            </p>
                          )}
                          <small>
                            {m.job.attribution || m.job.source} · Last seen{" "}
                            {new Date(
                              picks.last_seen[m.job.job_id] ||
                                m.job.retrieved_at,
                            ).toLocaleString()}
                          </small>
                          <div className="bar action">
                            {(m.job.source_url || m.job.application_url) && (
                              <a
                                href={m.job.source_url || m.job.application_url}
                                target="_blank"
                                rel="noreferrer"
                              >
                                Original listing <ArrowUpRight />
                              </a>
                            )}
                            <button
                              disabled={!!busy}
                              className="outline"
                              onClick={() =>
                                run("Checking evidence", async () => {
                                  const job = await api<Job>(
                                    "detail?job_id=" +
                                      encodeURIComponent(m.job.job_id),
                                    {},
                                  );
                                  if (!job.description)
                                    throw Error(
                                      "Description unavailable. Paste the employer's posting into Fit check.",
                                    );
                                  const text = job.description.slice(0, 30000);
                                  const result = await api<Report>("check", {
                                    description: text,
                                    experience,
                                    model: "rules",
                                  });
                                  post(text);
                                  example(false);
                                  choose("rules");
                                  setReport(result);
                                  go("Fit check");
                                })
                              }
                            >
                              Why this job? <ChevronRight />
                            </button>
                          </div>
                        </article>
                      ))}
                    </div>
                  )}
                </>
              )}
              {status && (
                <p className="note">
                  {status.last_success
                    ? "Most recent source refresh · " +
                      new Date(status.last_success).toLocaleString()
                    : "No successful refresh recorded"}{" "}
                  · {status.failed} sources reporting errors
                </p>
              )}
              {status?.indexed === 0 && (
                <div className="panel result">
                  <h3>Your job index is empty</h3>
                  <p>
                    Fetch public listings with this command in the project
                    directory. You can still use Fit check with a pasted job.
                  </p>
                  <pre>uv run --locked --extra web career-ingest</pre>
                  <button
                    className="link"
                    disabled={!!busy}
                    onClick={() =>
                      run("Refreshing", async () => {
                        setStatus(await api<Status>("status"));
                        setPicks(undefined);
                      })
                    }
                  >
                    Recheck index
                  </button>
                </div>
              )}
            </>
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
