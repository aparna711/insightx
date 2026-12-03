import React, { useEffect, useMemo, useState } from "react";
import { useOutletContext } from "react-router-dom";
import {
  AlertCircle,
  CheckCircle2,
  Database,
  Loader2,
  Send,
  ShieldCheck,
  Sparkles,
} from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { fetchRevenueTrend } from "../api/analyticsApi";
import { extractApiError } from "../api/client";
import { askAiAnalyst, fetchAiSuggestions } from "../api/intelligenceApi";
import { AppShellOutletContext } from "../components/layout/AppShell";
import { useTheme } from "../hooks/useTheme";
import { AiAskResponse } from "../types/intelligence";
import { formatCompactINR, formatINR, formatNumber } from "../utils/format";
import { computeDateWindow, resolveAnchorEndDate } from "../utils/timeframe";

interface ChatMessage {
  id: string;
  role: "user" | "assistant";
  text: string;
  response?: AiAskResponse;
}

const FALLBACK_PROMPTS = [
  "Which five products generated the highest revenue?",
  "Which branch has the highest wastage?",
  "Compare revenue across branches.",
  "Show the monthly revenue trend.",
];

export const AiAnalystPage: React.FC = () => {
  const { timeframe, setResolvedDateLabel } =
    useOutletContext<AppShellOutletContext>();
  const { resolvedTheme } = useTheme();

  const [suggestions, setSuggestions] = useState<string[]>(FALLBACK_PROMPTS);
  const [geminiConfigured, setGeminiConfigured] = useState<boolean>(true);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [input, setInput] = useState<string>("");
  const [loading, setLoading] = useState<boolean>(false);
  const [error, setError] = useState<string | null>(null);
  const [anchorEnd, setAnchorEnd] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    (async () => {
      try {
        const [sugRes, trendRes] = await Promise.all([
          fetchAiSuggestions(),
          fetchRevenueTrend({}, "day"),
        ]);
        if (!active) return;
        setSuggestions(sugRes.suggestions);
        setGeminiConfigured(sugRes.gemini_configured);
        setAnchorEnd(resolveAnchorEndDate(trendRes.series));
      } catch {
        // Non-blocking
      }
    })();
    return () => {
      active = false;
    };
  }, []);

  const dateWindow = useMemo(
    () => computeDateWindow(timeframe, anchorEnd),
    [timeframe, anchorEnd]
  );

  useEffect(() => {
    setResolvedDateLabel(dateWindow.label);
  }, [dateWindow.label, setResolvedDateLabel]);

  const lastAssistantResponse = useMemo(() => {
    for (let i = messages.length - 1; i >= 0; i -= 1) {
      if (messages[i].role === "assistant" && messages[i].response) {
        return messages[i].response!;
      }
    }
    return null;
  }, [messages]);

  const colors = useMemo(
    () => ({
      brand: resolvedTheme === "dark" ? "#9185FF" : "#7565F6",
      emerald: "#27B78A",
      grid: resolvedTheme === "dark" ? "#222E46" : "#E8ECF4",
      axis: resolvedTheme === "dark" ? "#9AA8BD" : "#8490A5",
      tooltipBg: resolvedTheme === "dark" ? "#1B263B" : "#FFFFFF",
      tooltipBorder: resolvedTheme === "dark" ? "#263249" : "#E4E8F2",
    }),
    [resolvedTheme]
  );

  const sendQuestion = async (questionText: string) => {
    const trimmed = questionText.trim();
    if (!trimmed || loading) return;

    const userMsg: ChatMessage = {
      id: `u-${Date.now()}`,
      role: "user",
      text: trimmed,
    };
    const historyPayload = messages.slice(-6).map((m) => ({
      role: m.role,
      content: m.text,
    }));

    setMessages((prev) => [...prev, userMsg]);
    setInput("");
    setError(null);
    setLoading(true);

    try {
      const res = await askAiAnalyst({
        question: trimmed,
        history: historyPayload,
        filters: {
          start_date: dateWindow.start_date,
          end_date: dateWindow.end_date,
        },
      });
      const assistantMsg: ChatMessage = {
        id: `a-${Date.now()}`,
        role: "assistant",
        text: res.answer,
        response: res,
      };
      setMessages((prev) => [...prev, assistantMsg]);
    } catch (err) {
      setError(extractApiError(err));
    } finally {
      setLoading(false);
    }
  };

  const formatCellValue = (col: string, val: unknown): string => {
    if (val === null || val === undefined) return "—";
    if (typeof val === "number") {
      if (
        /(revenue|profit|cogs|value|loss|amount|price|cost)/i.test(col) &&
        !/pct|rate|margin/i.test(col)
      ) {
        return formatINR(val);
      }
      if (/pct|rate|margin/i.test(col)) {
        return `${val.toFixed(1)}%`;
      }
      return formatNumber(val);
    }
    return String(val);
  };

  return (
    <div className="grid grid-cols-1 gap-5 lg:grid-cols-12">
      {/* Left Card: AI Data Analyst Chat (matches ask_chatbot.png) */}
      <section className="insightx-card flex min-h-[640px] flex-col rounded-2xl lg:col-span-8">
        {/* Header */}
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-borderc px-5 py-4">
          <div className="flex items-center gap-2.5">
            <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-brand-soft text-brand">
              <Sparkles className="h-4 w-4" />
            </div>
            <div>
              <h2 className="text-sm font-bold text-ink-primary">AI Data Analyst</h2>
              <p className="text-[11px] text-ink-secondary">
                Gemini + verified analytics
              </p>
            </div>
          </div>

          <span className="inline-flex items-center gap-1.5 rounded-full bg-[#27B78A]/15 px-3 py-1 text-[11px] font-bold uppercase tracking-wider text-[#27B78A]">
            <span className="h-1.5 w-1.5 rounded-full bg-[#27B78A]" />
            GROUNDED
          </span>
        </div>

        {/* Backend Key Warning if not configured */}
        {!geminiConfigured && (
          <div className="mx-5 mt-4 flex items-start gap-2 rounded-xl border border-[#F4AD4E]/40 bg-[#F4AD4E]/10 p-3 text-xs text-[#F4AD4E]">
            <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
            <span>
              <code>GEMINI_API_KEY</code> is not configured in{" "}
              <code>backend/.env</code>. Add your server-side Gemini API key and restart
              FastAPI to run live natural-language queries.
            </span>
          </div>
        )}

        {/* Messages Area */}
        <div className="flex-1 space-y-4 overflow-y-auto p-5">
          {messages.length === 0 ? (
            <div className="py-6">
              <div className="text-sm font-semibold text-ink-primary">
                Ask a question about your supermarket performance
              </div>
              <p className="mt-1 text-xs text-ink-secondary">
                Every query is compiled into an allowlisted, read-only SQLAlchemy query
                against MySQL before Gemini explains the verified figures.
              </p>
              <div className="mt-4 flex flex-wrap gap-2">
                {suggestions.map((prompt) => (
                  <button
                    key={prompt}
                    type="button"
                    onClick={() => void sendQuestion(prompt)}
                    className="rounded-xl border border-borderc bg-elevated/60 px-3.5 py-2 text-left text-xs font-medium text-ink-primary hover:border-brand hover:bg-brand-soft/40"
                  >
                    {prompt}
                  </button>
                ))}
              </div>
            </div>
          ) : (
            messages.map((msg) => (
              <div
                key={msg.id}
                className={`flex flex-col ${
                  msg.role === "user" ? "items-end" : "items-start"
                }`}
              >
                {msg.role === "user" ? (
                  <div className="max-w-xl rounded-2xl rounded-tr-sm bg-[#7565F6] px-4 py-2.5 text-xs font-medium text-white shadow-sm">
                    {msg.text}
                  </div>
                ) : (
                  <div className="w-full space-y-3 rounded-2xl border border-borderc bg-elevated/35 p-4 text-xs">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span className="inline-flex items-center gap-1.5 rounded-full bg-[#27B78A]/15 px-2.5 py-0.5 text-[10px] font-bold text-[#27B78A]">
                        <Database className="h-3 w-3" />
                        Verified SQL result · {msg.response?.trust_metadata.validated_table} (
                        {msg.response?.trust_metadata.rows_returned ?? 0} rows)
                      </span>
                      {msg.response?.clarification_needed && (
                        <span className="rounded-full bg-[#F4AD4E]/15 px-2.5 py-0.5 text-[10px] font-bold text-[#F4AD4E]">
                          Clarification requested
                        </span>
                      )}
                    </div>

                    {/* Verified Summary */}
                    {msg.response && (
                      <div className="space-y-2">
                        <div className="rounded-xl border border-borderc bg-card p-3">
                          <div className="text-[10px] font-bold uppercase tracking-wider text-[#27B78A]">
                            Verified figures
                          </div>
                          <p className="mt-1 whitespace-pre-line text-xs leading-relaxed text-ink-primary">
                            {msg.response.verified_summary}
                          </p>
                        </div>

                        <div className="rounded-xl border border-borderc bg-card p-3">
                          <div className="text-[10px] font-bold uppercase tracking-wider text-brand">
                            AI interpretation
                          </div>
                          <p className="mt-1 whitespace-pre-line text-xs leading-relaxed text-ink-secondary">
                            {msg.response.interpretation}
                          </p>
                        </div>
                      </div>
                    )}

                    {/* Supporting Recharts Visualization */}
                    {msg.response?.chart_config &&
                      msg.response.verified_rows.length > 1 && (
                        <div className="rounded-xl border border-borderc bg-card p-3">
                          <div className="mb-2 text-[11px] font-semibold text-ink-primary">
                            {msg.response.chart_config.title}
                          </div>
                          <div className="h-52 w-full">
                            <ResponsiveContainer width="100%" height="100%">
                              {msg.response.chart_config.chart_type === "line" ? (
                                <LineChart data={msg.response.verified_rows}>
                                  <CartesianGrid strokeDasharray="3 3" stroke={colors.grid} vertical={false} />
                                  <XAxis
                                    dataKey={msg.response.chart_config.x_key}
                                    tick={{ fill: colors.axis, fontSize: 10 }}
                                    axisLine={false}
                                    tickLine={false}
                                  />
                                  <YAxis
                                    tickFormatter={(v) => formatCompactINR(Number(v))}
                                    tick={{ fill: colors.axis, fontSize: 10 }}
                                    axisLine={false}
                                    tickLine={false}
                                    width={62}
                                  />
                                  <Tooltip
                                    contentStyle={{
                                      backgroundColor: colors.tooltipBg,
                                      borderColor: colors.tooltipBorder,
                                      borderRadius: "10px",
                                      fontSize: "11px",
                                    }}
                                  />
                                  {msg.response.chart_config.y_keys.map((yk, idx) => (
                                    <Line
                                      key={yk}
                                      type="monotone"
                                      dataKey={yk}
                                      stroke={idx === 0 ? colors.brand : colors.emerald}
                                      strokeWidth={2}
                                    />
                                  ))}
                                </LineChart>
                              ) : (
                                <BarChart data={msg.response.verified_rows}>
                                  <CartesianGrid strokeDasharray="3 3" stroke={colors.grid} vertical={false} />
                                  <XAxis
                                    dataKey={msg.response.chart_config.x_key}
                                    tick={{ fill: colors.axis, fontSize: 10 }}
                                    axisLine={false}
                                    tickLine={false}
                                  />
                                  <YAxis
                                    tickFormatter={(v) => formatCompactINR(Number(v))}
                                    tick={{ fill: colors.axis, fontSize: 10 }}
                                    axisLine={false}
                                    tickLine={false}
                                    width={62}
                                  />
                                  <Tooltip
                                    contentStyle={{
                                      backgroundColor: colors.tooltipBg,
                                      borderColor: colors.tooltipBorder,
                                      borderRadius: "10px",
                                      fontSize: "11px",
                                    }}
                                  />
                                  {msg.response.chart_config.y_keys.map((yk, idx) => (
                                    <Bar
                                      key={yk}
                                      dataKey={yk}
                                      fill={idx === 0 ? colors.brand : colors.emerald}
                                      radius={[5, 5, 0, 0]}
                                    />
                                  ))}
                                </BarChart>
                              )}
                            </ResponsiveContainer>
                          </div>
                        </div>
                      )}

                    {/* Supporting Table */}
                    {msg.response && msg.response.verified_rows.length > 0 && (
                      <div className="overflow-x-auto rounded-xl border border-borderc bg-card">
                        <table className="w-full text-left text-[11px] tabular-nums">
                          <thead className="border-b border-borderc bg-elevated font-semibold uppercase text-ink-secondary">
                            <tr>
                              {msg.response.columns.map((col) => (
                                <th key={col} className="whitespace-nowrap px-3 py-2">
                                  {col}
                                </th>
                              ))}
                            </tr>
                          </thead>
                          <tbody className="divide-y divide-borderc/60">
                            {msg.response.verified_rows.map((row, rIdx) => (
                              <tr key={rIdx}>
                                {msg.response!.columns.map((col) => (
                                  <td key={col} className="whitespace-nowrap px-3 py-2 text-ink-primary">
                                    {formatCellValue(col, row[col])}
                                  </td>
                                ))}
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      </div>
                    )}

                    {/* Follow-up Question Chips */}
                    {msg.response && msg.response.follow_up_questions.length > 0 && (
                      <div className="flex flex-wrap gap-1.5 pt-1">
                        {msg.response.follow_up_questions.map((fq) => (
                          <button
                            key={fq}
                            type="button"
                            onClick={() => void sendQuestion(fq)}
                            className="rounded-full border border-borderc bg-card px-2.5 py-1 text-[11px] font-medium text-brand hover:bg-brand-soft"
                          >
                            {fq}
                          </button>
                        ))}
                      </div>
                    )}
                  </div>
                )}
              </div>
            ))
          )}

          {loading && (
            <div className="flex items-center gap-2 text-xs text-ink-secondary">
              <Loader2 className="h-4 w-4 animate-spin text-brand" />
              Validating query plan and executing parameterized MySQL query...
            </div>
          )}

          {error && (
            <div className="flex items-start gap-2 rounded-xl border border-rose-500/30 bg-rose-500/10 p-3 text-xs text-rose-500">
              <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
              <span>{error}</span>
            </div>
          )}
        </div>

        {/* Input Bar */}
        <form
          onSubmit={(e) => {
            e.preventDefault();
            void sendQuestion(input);
          }}
          className="flex items-center gap-2.5 border-t border-borderc p-4"
        >
          <input
            type="text"
            value={input}
            onChange={(e) => setInput(e.target.value)}
            placeholder="Ask a question about branches, revenue, wastage, or products..."
            className="flex-1 rounded-xl border border-borderc bg-elevated px-3.5 py-2.5 text-xs text-ink-primary placeholder:text-ink-secondary focus:border-brand focus:outline-none"
          />
          <button
            type="submit"
            disabled={loading || !input.trim()}
            className="inline-flex items-center gap-1.5 rounded-xl bg-[#7565F6] px-4 py-2.5 text-xs font-semibold text-white hover:opacity-95 disabled:opacity-50"
          >
            <Send className="h-3.5 w-3.5" />
            Ask
          </button>
        </form>
      </section>

      {/* Right Card: Trust layer (matches ask_chatbot.png) */}
      <aside className="insightx-card flex flex-col justify-between rounded-2xl p-5 lg:col-span-4">
        <div className="space-y-4">
          <div className="flex items-center gap-2.5">
            <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-[#27B78A]/15 text-[#27B78A]">
              <ShieldCheck className="h-5 w-5" />
            </div>
            <div>
              <h2 className="text-base font-bold text-ink-primary">Trust layer</h2>
              <p className="text-xs text-ink-secondary">
                Read-only grounded analytics architecture
              </p>
            </div>
          </div>

          <div className="space-y-3">
            {[
              {
                title: "Verified values",
                desc: "Every metric and Rupee figure is computed directly by MySQL via SQLAlchemy—Gemini never invents numbers.",
              },
              {
                title: "Validated plan",
                desc: "Natural-language questions compile into an allowlisted JSON plan (tables, metrics, filters, limit ≤ 50); arbitrary LLM SQL is never executed.",
              },
              {
                title: "Interpretation",
                desc: "Verified database facts are clearly separated from AI business commentary, and ambiguous prompts trigger clarification.",
              },
            ].map((item) => (
              <div
                key={item.title}
                className="rounded-xl border border-borderc bg-elevated/40 p-3.5 text-xs"
              >
                <div className="flex items-center gap-2 font-semibold text-ink-primary">
                  <CheckCircle2 className="h-4 w-4 text-[#27B78A]" />
                  {item.title}
                </div>
                <p className="mt-1 leading-relaxed text-ink-secondary">{item.desc}</p>
              </div>
            ))}
          </div>
        </div>

        {lastAssistantResponse && (
          <div className="mt-5 rounded-xl border border-borderc bg-elevated/50 p-3.5 text-[11px]">
            <div className="font-bold uppercase tracking-wider text-ink-secondary">
              Last query audit
            </div>
            <div className="mt-1.5 space-y-1 text-ink-primary tabular-nums">
              <div>
                Table:{" "}
                <code className="text-brand">
                  {lastAssistantResponse.trust_metadata.validated_table}
                </code>
              </div>
              <div>
                Rows returned:{" "}
                <span className="font-semibold">
                  {lastAssistantResponse.trust_metadata.rows_returned}
                </span>{" "}
                (cap {lastAssistantResponse.trust_metadata.row_limit_applied})
              </div>
              <details className="mt-1">
                <summary className="cursor-pointer font-semibold text-brand">
                  Inspect validated plan & SQL summary
                </summary>
                <pre className="mt-1.5 max-h-40 overflow-auto rounded-lg bg-card p-2 text-[10px] text-ink-secondary">
                  {lastAssistantResponse.trust_metadata.audit_query_summary}
                </pre>
              </details>
            </div>
          </div>
        )}
      </aside>
    </div>
  );
};
