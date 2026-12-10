import React, { useEffect, useState } from 'react';
import { apiFetch } from '../lib/api';

// Fork extension (fork_ext/ on the server): instructions the AI follows when
// it picks moments and writes titles, descriptions and hooks. "Every video" is
// saved on the server; "this video" travels with the job as clip_instructions.
// Renders nothing when the server does not offer them (hosted edition).
export default function AiInstructions({ value, onChange }) {
    const [limits, setLimits] = useState(null);
    const [saved, setSaved] = useState('');
    const [draft, setDraft] = useState('');
    const [status, setStatus] = useState('');

    useEffect(() => {
        let cancelled = false;
        apiFetch('/api/fork/instructions')
            .then((r) => (r.ok ? r.json() : null))
            .then((data) => {
                if (cancelled || !data) return;
                setLimits({ global: data.max_chars, job: data.job_max_chars });
                setSaved(data.instructions || '');
                setDraft(data.instructions || '');
            })
            .catch(() => {});
        return () => { cancelled = true; };
    }, []);

    if (!limits) return null;

    const saveGlobal = async () => {
        setStatus('saving…');
        try {
            const res = await apiFetch('/api/fork/instructions', {
                method: 'PUT',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ instructions: draft }),
            });
            const data = await res.json().catch(() => ({}));
            if (!res.ok) {
                setStatus(typeof data.detail === 'string' ? data.detail : 'could not save');
                return;
            }
            setSaved(data.instructions || '');
            setDraft(data.instructions || '');
            setStatus('saved');
        } catch {
            setStatus('could not save');
        }
    };

    return (
        <div className="col-span-1 sm:col-span-3 pt-3 sm:pt-1 border-t border-rule space-y-3">
            <div>
                <p className="eyebrow mb-1.5">ai instructions · every video</p>
                <textarea
                    value={draft}
                    onChange={(e) => { setDraft(e.target.value); setStatus(''); }}
                    maxLength={limits.global}
                    rows={3}
                    placeholder="e.g. Write titles, descriptions and hooks in the third person."
                    className="input-field text-xs"
                    aria-label="AI instructions for every video"
                />
                <div className="mt-1 flex items-center justify-between gap-2 text-[11px] text-muted">
                    <span>{status || `${draft.length}/${limits.global} · saved on this server`}</span>
                    <button
                        type="button"
                        onClick={saveGlobal}
                        disabled={draft === saved}
                        className="text-xs text-ink2 hover:text-brass disabled:opacity-40 lowercase transition-colors"
                    >
                        save
                    </button>
                </div>
            </div>
            <div>
                <p className="eyebrow mb-1.5">ai instructions · this video</p>
                <textarea
                    value={value}
                    onChange={(e) => onChange(e.target.value)}
                    maxLength={limits.job}
                    rows={2}
                    placeholder="e.g. Only fails. / Only moments where someone speaks Spanish."
                    className="input-field text-xs"
                    aria-label="AI instructions for this video"
                />
                <p className="mt-1 text-[11px] leading-relaxed text-muted">
                    The AI follows these when it picks moments and writes the texts. They
                    narrow what it looks for; clip lengths and limits above still apply.
                    Telling a streamer apart from game dialogue is a best guess: the AI
                    only reads the transcript.
                </p>
            </div>
        </div>
    );
}
