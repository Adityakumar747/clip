'use client';
import './editor.css';

import React, { useState, useEffect } from 'react';
import { JobStatusResponse, ClipMeta, API_BASE_URL } from '@/lib/constants';
import {
  Download, CheckCircle2, ShieldCheck, Film, Trophy, Crown, Copy,
  Check, Hash, MessageSquareQuote, ChevronDown, ChevronUp, Send, X, Loader2,
  Scissors,
} from 'lucide-react';
import confetti from 'canvas-confetti';
import { importClipsFromJob } from '@/lib/shortsApi';
import VideoTimelineEditorModal from '@/components/VideoTimelineEditorModal';

interface Props {
  jobData: JobStatusResponse;
  onReset: () => void;
}

function ClipCard({
  clip,
  index,
  onEdit,
}: {
  clip: ClipMeta;
  index: number;
  onEdit?: () => void;
}) {
  const [copiedField, setCopiedField] = React.useState<string | null>(null);
  const [showAltTitles, setShowAltTitles] = React.useState(false);

  const copyToClipboard = (text: string, fieldKey: string) => {
    navigator.clipboard.writeText(text);
    setCopiedField(fieldKey);
    setTimeout(() => setCopiedField(null), 2000);
  };

  const isMaster = Boolean(clip.is_master_reel);
  const hashtagsFormatted = (clip.hashtags || []).map(h => h.startsWith('#') ? h : `#${h}`).join(' ');

  return (
    <div
      className={`bg-zinc-900 border rounded-3xl overflow-hidden shadow-2xl flex flex-col group transition duration-300 relative ${
        isMaster
          ? 'border-amber-500/80 ring-2 ring-amber-500/30 shadow-amber-500/10'
          : 'border-zinc-800 hover:border-purple-500/50'
      }`}
    >
      {/* Master Reel Banner */}
      {isMaster && (
        <div className="bg-gradient-to-r from-amber-500 via-orange-500 to-amber-600 px-4 py-1.5 flex items-center justify-between text-zinc-950 font-black text-xs tracking-wider uppercase shadow-md">
          <span className="flex items-center gap-1.5">
            <Crown className="w-3.5 h-3.5 fill-current" />
            Top Pick: Master Reel
          </span>
          <span className="text-[10px] bg-black/20 text-zinc-950 px-2 py-0.5 rounded-full font-bold">
            Highest Virality
          </span>
        </div>
      )}

      {/* Vertical Video Player Preview (9:16 Aspect) */}
      <div className="relative aspect-[9/16] bg-black overflow-hidden">
        <video
          key={`${clip.clip_id}-${clip.updated_at || 0}`}
          src={`${API_BASE_URL}${clip.download_url}?v=${clip.updated_at || clip.clip_id}`}
          controls
          className="w-full h-full object-cover"
          poster=""
        />
        <div className="absolute top-3 left-3 bg-black/70 backdrop-blur-md px-3 py-1 rounded-full text-xs font-bold text-zinc-200 border border-white/10 flex items-center gap-1.5">
          <Film className="w-3.5 h-3.5 text-purple-400" />
          Clip #{index + 1}
        </div>
        <div className="absolute top-3 right-3 bg-purple-600/90 text-white px-3 py-1 rounded-full text-xs font-black shadow-lg flex items-center gap-1">
          <Trophy className="w-3.5 h-3.5 text-amber-300" />
          {clip.score == null ? "Auto Edit" : clip.score + "/10"}
        </div>
      </div>

      {/* Metadata & Actions */}
      <div className="p-6 flex-1 flex flex-col justify-between space-y-4">
        <div className="space-y-3">
          <div className="flex items-start justify-between gap-2">
            <h3 className="font-bold text-zinc-100 text-base leading-snug">{clip.title}</h3>
            <button
              onClick={() => copyToClipboard(clip.title, `title-${clip.clip_id}`)}
              title="Copy Title"
              className="text-zinc-500 hover:text-purple-400 transition p-1 shrink-0"
            >
              {copiedField === `title-${clip.clip_id}` ? (
                <Check className="w-4 h-4 text-emerald-400" />
              ) : (
                <Copy className="w-4 h-4" />
              )}
            </button>
          </div>

          <p className="text-xs text-purple-300 font-semibold bg-purple-950/50 border border-purple-800/40 p-2.5 rounded-xl">
            Hook: &quot;{clip.hook_text}&quot;
          </p>

          {/* Social Caption */}
          {clip.description && (
            <div className="bg-zinc-950/70 border border-zinc-800/60 rounded-xl p-3 text-xs text-zinc-300 space-y-1.5">
              <div className="flex items-center justify-between text-zinc-400 font-medium">
                <span className="flex items-center gap-1 text-[11px] text-zinc-400">
                  <MessageSquareQuote className="w-3.5 h-3.5 text-purple-400" /> Caption
                </span>
                <button
                  onClick={() => copyToClipboard(clip.description || '', `desc-${clip.clip_id}`)}
                  className="hover:text-zinc-200 transition text-[11px] flex items-center gap-1"
                >
                  {copiedField === `desc-${clip.clip_id}` ? (
                    <span className="text-emerald-400 flex items-center gap-1 font-bold"><Check className="w-3 h-3" /> Copied</span>
                  ) : (
                    <span className="flex items-center gap-1 text-zinc-500 hover:text-zinc-300"><Copy className="w-3 h-3" /> Copy</span>
                  )}
                </button>
              </div>
              <p className="line-clamp-3 italic text-zinc-400 leading-relaxed">{clip.description}</p>
            </div>
          )}

          {/* Hashtags Chips */}
          {clip.hashtags && clip.hashtags.length > 0 && (
            <div className="space-y-1.5">
              <div className="flex items-center justify-between">
                <span className="text-[11px] font-semibold text-zinc-400 flex items-center gap-1">
                  <Hash className="w-3 h-3 text-pink-400" /> Tags
                </span>
                <button
                  onClick={() => copyToClipboard(hashtagsFormatted, `hash-${clip.clip_id}`)}
                  className="text-[10px] text-zinc-500 hover:text-zinc-300 transition"
                >
                  {copiedField === `hash-${clip.clip_id}` ? (
                    <span className="text-emerald-400 font-bold">Copied All</span>
                  ) : (
                    'Copy Tags'
                  )}
                </button>
              </div>
              <div className="flex flex-wrap gap-1.5">
                {clip.hashtags.map((tag, tIdx) => (
                  <span
                    key={tIdx}
                    className="text-[10px] bg-zinc-800/80 hover:bg-zinc-700/80 text-zinc-300 px-2 py-0.5 rounded-md border border-zinc-700/40"
                  >
                    #{tag.replace(/^#/, '')}
                  </span>
                ))}
              </div>
            </div>
          )}

          {/* Alternative Titles Accordion */}
          {clip.alt_titles && clip.alt_titles.length > 0 && (
            <div className="border-t border-zinc-800/60 pt-2">
              <button
                type="button"
                onClick={() => setShowAltTitles(!showAltTitles)}
                className="w-full flex items-center justify-between text-xs text-zinc-400 hover:text-zinc-200 transition py-1"
              >
                <span className="font-medium text-[11px]">Alt Title Angles ({clip.alt_titles.length})</span>
                {showAltTitles ? <ChevronUp className="w-3.5 h-3.5" /> : <ChevronDown className="w-3.5 h-3.5" />}
              </button>
              {showAltTitles && (
                <div className="space-y-1.5 mt-2">
                  {clip.alt_titles.map((at, atIdx) => (
                    <div
                      key={atIdx}
                      className="flex items-center justify-between bg-zinc-950 border border-zinc-800/70 rounded-lg px-2.5 py-1.5 text-xs text-zinc-300 gap-2"
                    >
                      <span className="truncate text-[11px]">{at}</span>
                      <button
                        onClick={() => copyToClipboard(at, `alt-${clip.clip_id}-${atIdx}`)}
                        className="text-zinc-500 hover:text-purple-400 shrink-0"
                      >
                        {copiedField === `alt-${clip.clip_id}-${atIdx}` ? (
                          <Check className="w-3 h-3 text-emerald-400" />
                        ) : (
                          <Copy className="w-3 h-3" />
                        )}
                      </button>
                    </div>
                  ))}
                </div>
              )}
            </div>
          )}

          <p className="text-[11px] text-zinc-500 leading-relaxed italic">{clip.reason}</p>
        </div>

        <div className="pt-3 border-t border-zinc-800/80 flex items-center justify-between gap-2">
          <span className="text-xs text-zinc-500 font-mono">{clip.duration}s</span>
          <div className="flex items-center gap-2">
            {onEdit && (
              <button
                type="button"
                onClick={onEdit}
                className="bg-zinc-800 hover:bg-amber-600/20 text-amber-300 border border-amber-500/40 font-bold text-xs px-3 py-2.5 rounded-xl transition duration-200 flex items-center gap-1.5"
              >
                <Scissors className="w-3.5 h-3.5" /> Edit
              </button>
            )}
            {clip.srt_url && <a className="cs-btn" download href={API_BASE_URL + clip.srt_url}>
              <Download size={14}/> SRT</a>}
            <a
              href={`${API_BASE_URL}${clip.download_url}`}
              download
              className="bg-zinc-800 hover:bg-purple-600 text-zinc-200 hover:text-white font-bold text-xs px-4 py-2.5 rounded-xl transition duration-200 flex items-center gap-2"
            >
              <Download className="w-4 h-4" /> Download MP4
            </a>
          </div>
        </div>
      </div>
    </div>
  );
}


export function SendToPublisherModal({jobData, onClose}: {jobData: JobStatusResponse; onClose: () => void}) {
  const clips = jobData.clips;
  const [selected, setSelected] = useState(clips.map((_, i) => i));
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const [imported, setImported] = useState<string[]>([]);

  async function send() {
    setLoading(true);
    setError('');
    try {
      const result = await importClipsFromJob({
        job_id: jobData.job_id,
        clip_indices: selected.map(i => clips[i].clip_index ?? (i + 1)),
        language: 'auto',
        auto_schedule: false,
      });
      setImported(result.videos.map(v => v.video_id));
      if (result.errors.length || !result.imported_count) {
        setError('Some files could not be imported. Check that the clips have finished rendering.');
      }
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Import failed');
    } finally {
      setLoading(false);
    }
  }

  return <div className="fixed inset-0 z-50 bg-black/70 flex items-center justify-center p-4" role="dialog" aria-modal="true" aria-labelledby="send-to-publisher">
    <section className="w-full max-w-xl max-h-[85vh] overflow-auto rounded-3xl border p-6 space-y-5" style={{background:'var(--cs-panel,#242528)',color:'var(--cs-ink,#fff)',borderColor:'var(--cs-rule,#434448)'}}>
      <header className="flex justify-between gap-4 items-center">
        <h3 id="send-to-publisher" className="text-xl font-extrabold">{imported.length ? 'Added to your library' : 'Send to Publisher'}</h3>
        <button disabled={loading} aria-label="Close" onClick={onClose}><X size={18}/></button>
      </header>
      {imported.length > 0 ? <>
        <p>{imported.length} clip{imported.length === 1 ? '' : 's'} saved. Choose an account and approve the schedule in Publisher before anything uploads.</p>
        <button className="px-4 py-3 rounded-xl text-black font-bold" style={{background:'var(--cs-accent,#ffd24e)'}} onClick={() => {
          sessionStorage.setItem('publisherSelection', JSON.stringify(imported));
          window.dispatchEvent(new CustomEvent('switch-to-publisher-tab', {detail:{tab:'publisher'}}));
          onClose();
        }}>Open Publisher →</button>
      </> : <>
        <p className="text-sm">Save clips to your local video library. You can review the schedule and destination there.</p>
        <div className="flex gap-4 text-sm">
          <button onClick={() => setSelected(clips.map((_, i) => i))}>Select all</button>
          <button onClick={() => setSelected([])}>Clear</button>
        </div>
        {clips.map((clip, i) => <label className="flex gap-3 items-center cursor-pointer" key={clip.clip_id || i}>
          <input type="checkbox" checked={selected.includes(i)} onChange={() => setSelected(ids => ids.includes(i) ? ids.filter(n => n !== i) : [...ids, i])} />
          <strong>{clip.title || 'Clip ' + (i+1)}</strong>
        </label>)}
        <button disabled={loading || !selected.length} onClick={send} className="flex items-center gap-2 px-4 py-3 rounded-xl font-bold text-black disabled:opacity-50" style={{background:'var(--cs-accent,#ffd24e)'}}>
          {loading ? <><Loader2 className="animate-spin" size={16}/> Saving…</> : <><Send size={16}/> Save {selected.length} to Publisher</>}
        </button>
      </>}
      {error && <p role="alert" className="text-sm">{error}</p>}
    </section>
  </div>;
}

export default function ResultsGallery({ jobData, onReset }: Props) {
  const [showPublisherModal, setShowPublisherModal] = useState(false);
  const [edited, setEdited] = useState<{source: ClipMeta[]; clips: ClipMeta[]}>();
  const clips = edited && edited.source === jobData.clips ? edited.clips : jobData.clips || [];
  const [editingClipIndex, setEditingClipIndex] = useState<number | null>(null);

  useEffect(() => {
    confetti({
      particleCount: 80,
      spread: 70,
      origin: { y: 0.6 },
    });
  }, []);

  const countMismatch = jobData.requested_count !== jobData.actual_count;

  return (
    <div className="cs-themed max-w-6xl mx-auto space-y-10">
      <VideoTimelineEditorModal
        isOpen={editingClipIndex !== null}
        onClose={() => setEditingClipIndex(null)}
        target={
          editingClipIndex !== null
            ? { kind: 'clip', jobId: jobData.job_id, clipIndex: editingClipIndex }
            : null
        }
        onSaved={updated => {
          const updatedClip = updated as ClipMeta;
          setEdited({
            source: jobData.clips,
            clips: clips.map((c, i) =>
              (c.clip_index ?? i + 1) === (updatedClip.clip_index ?? editingClipIndex)
                ? updatedClip
                : c
            )
          });
        }}
      />
      {showPublisherModal && (
        <SendToPublisherModal
          jobData={{...jobData, clips}}
          onClose={() => setShowPublisherModal(false)}
        />
      )}

      {/* Top Banner */}
      <div className="bg-zinc-900 border border-zinc-800 rounded-3xl p-8 shadow-2xl flex flex-col md:flex-row items-center justify-between gap-6">
        <div className="space-y-2 text-center md:text-left">
          <div className="flex items-center justify-center md:justify-start gap-2">
            <span className="bg-emerald-500/10 text-emerald-400 border border-emerald-500/30 text-xs font-bold px-3 py-1 rounded-full flex items-center gap-1.5">
              <CheckCircle2 className="w-4 h-4" /> Processing Complete
            </span>
            <span className="bg-purple-500/10 text-purple-400 border border-purple-500/30 text-xs font-bold px-3 py-1 rounded-full">
              Job #{jobData.job_id}
            </span>
          </div>

          <h2 className="text-3xl font-black text-zinc-100 tracking-tight">
            Generated {jobData.actual_count} High-Quality Vertical Clips
          </h2>

          {countMismatch ? (
            <p className="text-sm text-amber-300 font-medium flex items-center justify-center md:justify-start gap-2 bg-amber-950/40 border border-amber-800/40 px-3 py-1.5 rounded-xl w-fit">
              <ShieldCheck className="w-4 h-4 text-amber-400 shrink-0" />
              You requested up to {jobData.requested_count} clips — {jobData.actual_count} moments cleared the quality threshold (6/10+), so that&apos;s what was produced.
            </p>
          ) : (
            <p className="text-sm text-zinc-400">
              All requested moments met virality standards. Ready for TikTok, Reels &amp; Shorts.
            </p>
          )}
        </div>

        {/* Action Buttons */}
        <div className="flex flex-col sm:flex-row items-center gap-3 shrink-0">
          {/* Send to Publisher Button */}
          <button
            onClick={() => setShowPublisherModal(true)}
            className="bg-gradient-to-r from-purple-600 to-indigo-600 hover:from-purple-500 hover:to-indigo-500 text-white font-extrabold px-7 py-4 rounded-2xl shadow-xl hover:shadow-purple-500/25 transition duration-200 flex items-center gap-3"
          >
            <Send className="w-5 h-5" />
            Send to Publisher
          </button>

          {/* Zip Download Button */}
          {jobData.zip_download_url && (
            <a
              href={`${API_BASE_URL}${jobData.zip_download_url}`}
              download
              className="bg-zinc-800 hover:bg-zinc-700 text-zinc-200 hover:text-white font-extrabold px-7 py-4 rounded-2xl shadow-xl transition duration-200 flex items-center gap-3 border border-zinc-700"
            >
              <Download className="w-5 h-5" />
              Download All (.zip)
            </a>
          )}
        </div>
      </div>

      {/* Grid of Vertical Video Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-8">
        {clips.map((clip, idx) => (
          <ClipCard
            key={`${clip.clip_id || idx}-${clip.updated_at || 0}`}
            clip={clip}
            index={idx}
            onEdit={() => setEditingClipIndex(clip.clip_index ?? idx + 1)}
          />
        ))}
      </div>

      {/* Bottom Start New Job Button */}
      <div className="text-center pt-6">
        <button
          onClick={onReset}
          className="text-zinc-400 hover:text-zinc-200 font-semibold text-sm underline underline-offset-4 transition"
        >
          Create Another Clipping Job
        </button>
      </div>
    </div>
  );
}
