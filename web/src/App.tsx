import { useEffect, useMemo, useState } from "react";
import { getSessionId, postChat } from "./api";
import { ChatPane } from "./components/ChatPane";
import { RecommendationCard } from "./components/RecommendationCard";
import type { ChatMessage, Recommendation } from "./types";

const SAMPLE_BRIEFS = [
  "Acme Shoes is a Retail advertiser running in the US with a $30,000 budget. They care most about click-through rate and do not have a hard impression goal.",
  "Burger Bazaar is a QSR advertiser running in the US with a $15,000 budget. They care most about in-view rate and want at least 800,000 impressions.",
  "CineVerse is an Entertainment advertiser running in EMEA with a $40,000 budget. They care most about click-through rate and want a straightforward recommendation.",
  "Stellar Bank is a Finance advertiser running in the US with a $20,000 budget. They care most about click-through rate and want at least 800,000 impressions.",
  "Wanderlust Air is a Travel advertiser running in APAC with an $18,000 budget. They care most about in-view rate and want at least 850,000 impressions.",
  "A new mobile app wants efficient awareness in the US with a $25,000 budget and strong in-view performance, but they have not provided their vertical.",
  "A Finance brand wants a recommendation for EMEA with a $25,000 budget, but they have not said whether they care more about click-through rate or in-view rate.",
];

export default function App() {
  const sessionId = useMemo(getSessionId, []);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const latestRecommendation: Recommendation | null = useMemo(() => {
    for (let i = messages.length - 1; i >= 0; i--) {
      const rec = messages[i]?.recommendation;
      if (rec) return rec;
    }
    return null;
  }, [messages]);

  useEffect(() => {
    if (messages.length === 0) {
      setMessages([
        {
          role: "assistant",
          content:
            "Paste a client brief — advertiser, vertical, geo, budget, and KPI — and I'll come back with a recommendation.",
        },
      ]);
    }
  }, [messages.length]);

  async function handleSend(text: string) {
    const trimmed = text.trim();
    if (!trimmed || pending) return;

    setError(null);
    setMessages((prev) => [...prev, { role: "user", content: trimmed }]);
    setPending(true);
    try {
      const res = await postChat({ session_id: sessionId, message: trimmed });
      setMessages((prev) => [
        ...prev,
        { role: "assistant", content: res.content, recommendation: res.recommendation },
      ]);
    } catch (e) {
      const msg = e instanceof Error ? e.message : String(e);
      setError(msg);
    } finally {
      setPending(false);
    }
  }

  function resetSession() {
    localStorage.removeItem("kargo.session_id");
    setMessages([]);
    window.location.reload();
  }

  return (
    <div className="min-h-screen flex flex-col">
      <header className="border-b border-slate-200 bg-white">
        <div className="mx-auto max-w-6xl px-6 py-4 flex items-center justify-between">
          <div>
            <h1 className="text-lg font-semibold">Kargo Media Recommender</h1>
            <p className="text-xs text-slate-500">
              Session <code className="font-mono">{sessionId.slice(0, 8)}</code>
            </p>
          </div>
          <button
            onClick={resetSession}
            className="text-xs text-slate-500 hover:text-slate-900 underline underline-offset-2"
          >
            new session
          </button>
        </div>
      </header>

      <main className="flex-1 mx-auto max-w-6xl w-full px-6 py-6 grid grid-cols-1 lg:grid-cols-5 gap-6">
        <section className="lg:col-span-3 flex flex-col min-h-0">
          <ChatPane
            messages={messages}
            onSend={handleSend}
            pending={pending}
            error={error}
            samples={SAMPLE_BRIEFS}
          />
        </section>

        <aside className="lg:col-span-2 flex flex-col min-h-0">
          {latestRecommendation ? (
            <RecommendationCard recommendation={latestRecommendation} />
          ) : (
            <div className="rounded-lg border border-dashed border-slate-300 bg-white p-6 text-sm text-slate-500">
              The recommendation card appears here once the brief is complete.
            </div>
          )}
        </aside>
      </main>
    </div>
  );
}
