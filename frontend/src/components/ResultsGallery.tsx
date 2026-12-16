'use client';

import React, { useState, useEffect } from 'react';
import { JobStatusResponse, ClipMeta, API_BASE_URL } from '@/lib/constants';
import {
  Download, Sparkles, CheckCircle2, ShieldCheck, Film, Trophy, Crown, Copy,
  Check, Hash, MessageSquareQuote, ChevronDown, ChevronUp, Send, X, Loader2,
  Calendar, Globe, Lock, Eye, Zap, AlertCircle, Scissors,
} from 'lucide-react';
import confetti from 'canvas-confetti';
import { importClipsFromJob, fetchChannels, ChannelItem } from '@/lib/shortsApi';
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
          src={`${API_BASE_URL}${clip.download_url}?v=${clip.updated_at || Date.now()}`}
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
          {clip.score}/10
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


const TIME_SLOTS = [
  { id: 'immediate', label: '⚡ Right Now', desc: 'Upload immediately' },
  { id: 'daily_6am', label: '🌅 6:00 AM', desc: 'Every day at 6 AM' },
  { id: 'daily_9am', label: '☀️ 9:00 AM', desc: 'Every day at 9 AM' },
  { id: 'daily_12pm', label: '🕛 12:00 PM', desc: 'Every day at noon' },
  { id: 'daily_3pm', label: '🌤️ 3:00 PM', desc: 'Every day at 3 PM' },
  { id: 'daily_6pm', label: '🌆 6:00 PM', desc: 'Every day at 6 PM' },
  { id: 'daily_8pm', label: '🌙 8:00 PM', desc: 'Every day at 8 PM' },
  { id: 'daily_10pm', label: '🌃 10:00 PM', desc: 'Every day at 10 PM' },
  { id: '2x_daily', label: '🔥 2× Daily', desc: '12 PM & 8 PM' },
  { id: '3x_daily', label: '⚡ 3× Daily', desc: '9 AM, 3 PM & 9 PM' },
  { id: 'every_4h', label: '⏱️ Every 4h', desc: 'Every 4 hours' },
  { id: 'every_8h', label: '🕐 Every 8h', desc: 'Every 8 hours' },
];

export function SendToPublisherModal({
  jobData,
  onClose,
}: {
  jobData: JobStatusResponse;
  onClose: () => void;
}) {
  const clips = jobData.clips;
  const [selectedIndices, setSelectedIndices] = useState<number[]>(
    clips.map((_, i) => i)
  );
  const [channels, setChannels] = useState<ChannelItem[]>([]);
  const [channelId, setChannelId] = useState('');
  const [platform, setPlatform] = useState<'youtube' | 'instagram'>('youtube');
  const [privacy, setPrivacy] = useState<'unlisted' | 'public' | 'private'>('unlisted');
  const [timeSlot, setTimeSlot] = useState('daily_10pm');
  const [niche, setNiche] = useState('general');
  const [loading, setLoading] = useState(false);
  const [result, setResult] = useState<{
    imported_count: number;
    errors: { error: string }[];
    scheduled_queue_ids: string[];
  } | null>(null);
  const [error, setError] = useState('');

  useEffect(() => {
    fetchChannels().then(setChannels).catch(() => {});
  }, []);

  const toggleClip = (idx: number) => {
    setSelectedIndices(prev =>
      prev.includes(idx) ? prev.filter(i => i !== idx) : [...prev, idx]
    );
  };

  const handleSend = async () => {
    if (selectedIndices.length === 0) {
      setError('Please select at least one clip.');
      return;
    }
    setLoading(true);
    setError('');
    try {
      // Get the actual clip_index values for selected clips
      const clipIndices = selectedIndices.map(i =>
        clips[i].clip_index ?? (i + 1)
      );
      const res = await importClipsFromJob({
        job_id: jobData.job_id,
        clip_indices: clipIndices,
        niche,
        language: 'en',
        channel_id: channelId || undefined,
        platform,
        privacy,
        auto_schedule: timeSlot !== 'immediate',
        time_slot: timeSlot === 'immediate' ? 'immediate' : timeSlot,
      });
      setResult(res);
    } catch (e: any) {
      setError(e.message || 'Import failed');
    } finally {
      setLoading(false);
    }
  };

  if (result) {
    return (
      <div className="fixed inset-0 z-50 bg-black/80 backdrop-blur-sm flex items-center justify-center p-4">
        <div className="bg-zinc-900 border border-zinc-700 rounded-3xl p-8 max-w-md w-full shadow-2xl text-center space-y-4">
          <div className="w-16 h-16 bg-emerald-500/20 rounded-full flex items-center justify-center mx-auto">
            <CheckCircle2 className="w-8 h-8 text-emerald-400" />
          </div>
          <h3 className="text-xl font-black text-white">Sent to Publisher!</h3>
          <p className="text-zinc-400 text-sm">
            <span className="text-emerald-400 font-bold">{result.imported_count} clip{result.imported_count !== 1 ? 's' : ''}</span> imported into the Publisher Hub
            {result.scheduled_queue_ids.length > 0 && (
              <> and <span className="text-purple-400 font-bold">scheduled for auto-upload</span></>
            )}.
          </p>
          {result.errors.length > 0 && (
            <p className="text-amber-400 text-xs bg-amber-950/40 border border-amber-800/40 rounded-xl p-3">
              {result.errors.length} clip(s) had errors. Check Publisher Hub for details.
            </p>
          )}
          <div className="flex gap-3 pt-2">
            <button
              onClick={onClose}
              className="flex-1 py-3 px-4 rounded-xl bg-zinc-800 text-zinc-300 text-sm font-medium hover:bg-zinc-700 transition-colors"
            >
              Close
            </button>
            <button
              onClick={() => {
                window.dispatchEvent(new CustomEvent('switch-to-publisher-tab', { detail: { tab: 'publisher' } }));
                onClose();
              }}
              className="flex-1 py-3 px-4 rounded-xl bg-gradient-to-r from-purple-600 to-indigo-600 text-white text-sm font-bold hover:from-purple-500 hover:to-indigo-500 transition-all"
            >
              Go to Publisher →
            </button>
          </div>
        </div>
      </div>
    );
  }

  return (
    <div className="fixed inset-0 z-50 bg-black/80 backdrop-blur-sm flex items-center justify-center p-4">
      <div className="bg-zinc-900 border border-zinc-700 rounded-3xl max-w-2xl w-full shadow-2xl flex flex-col max-h-[90vh]">
        {/* Header */}
        <div className="flex items-center justify-between p-6 border-b border-zinc-800">
          <div>
            <h3 className="text-lg font-black text-white flex items-center gap-2">
              <Send className="w-5 h-5 text-purple-400" />
              Send Clips to Publisher
            </h3>
            <p className="text-xs text-zinc-500 mt-1">No download needed — clips go directly to your publish queue</p>
          </div>
          <button onClick={onClose} className="text-zinc-500 hover:text-white transition-colors p-2 rounded-xl hover:bg-zinc-800">
            <X className="w-5 h-5" />
          </button>
        </div>

        <div className="overflow-y-auto flex-1 p-6 space-y-6">
          {/* Clip Selector */}
          <div>
            <div className="flex items-center justify-between mb-3">
              <span className="text-sm font-bold text-zinc-300">Select Clips to Send</span>
              <div className="flex gap-2">
                <button
                  onClick={() => setSelectedIndices(clips.map((_, i) => i))}
                  className="text-xs text-purple-400 hover:text-purple-300 font-medium"
                >
                  All
                </button>
                <span className="text-zinc-600">·</span>
                <button
                  onClick={() => setSelectedIndices([])}
                  className="text-xs text-zinc-500 hover:text-zinc-300 font-medium"
                >
                  None
                </button>
              </div>
            </div>
            <div className="grid grid-cols-2 sm:grid-cols-3 gap-2">
              {clips.map((clip, idx) => {
                const isSelected = selectedIndices.includes(idx);
                return (
                  <button
                    key={clip.clip_id || idx}
                    onClick={() => toggleClip(idx)}
                    className={`relative rounded-2xl border p-3 text-left transition-all ${
                      isSelected
                        ? 'border-purple-500 bg-purple-950/40 ring-1 ring-purple-500/50'
                        : 'border-zinc-700 bg-zinc-800/50 hover:border-zinc-600'
                    }`}
                  >
                    <div className="flex items-start justify-between gap-1 mb-1">
                      <span className="text-[11px] font-bold text-zinc-400">#{idx + 1}</span>
                      <div className={`w-4 h-4 rounded-full border-2 flex items-center justify-center shrink-0 ${
                        isSelected ? 'border-purple-400 bg-purple-500' : 'border-zinc-600'
                      }`}>
                        {isSelected && <Check className="w-2.5 h-2.5 text-white" />}
                      </div>
                    </div>
                    <p className="text-xs text-zinc-200 font-semibold leading-tight line-clamp-2">{clip.title}</p>
                    <div className="flex items-center gap-1.5 mt-1.5">
                      <span className="text-[10px] text-amber-400 font-bold flex items-center gap-0.5">
                        <Trophy className="w-2.5 h-2.5" />{clip.score}/10
                      </span>
                      <span className="text-[10px] text-zinc-500">{clip.duration}s</span>
                    </div>
                  </button>
                );
              })}
            </div>
            <p className="text-xs text-zinc-500 mt-2">
              {selectedIndices.length} of {clips.length} clips selected
            </p>
          </div>

          {/* Channel + Platform */}
          <div className="grid grid-cols-2 gap-4">
            <div>
              <label className="text-xs font-bold text-zinc-400 mb-2 block">Platform</label>
              <div className="flex gap-2">
                {(['youtube', 'instagram'] as const).map(p => (
                  <button
                    key={p}
                    onClick={() => setPlatform(p)}
                    className={`flex-1 py-2 rounded-xl text-xs font-bold transition-all capitalize ${
                      platform === p
                        ? 'bg-purple-600 text-white'
                        : 'bg-zinc-800 text-zinc-400 hover:bg-zinc-700'
                    }`}
                  >
                    {p === 'youtube' ? '▶ YouTube' : '📷 Instagram'}
                  </button>
                ))}
              </div>
            </div>
            <div>
              <label className="text-xs font-bold text-zinc-400 mb-2 block">Privacy</label>
              <select
                value={privacy}
                onChange={e => setPrivacy(e.target.value as any)}
                className="w-full bg-zinc-800 border border-zinc-700 rounded-xl px-3 py-2 text-sm text-zinc-200 focus:outline-none focus:border-purple-500"
              >
                <option value="unlisted">🔗 Unlisted</option>
                <option value="public">🌍 Public</option>
                <option value="private">🔒 Private</option>
              </select>
            </div>
          </div>

          <div className="grid grid-cols-2 gap-4">
            <div>
              <label className="text-xs font-bold text-zinc-400 mb-2 block">Channel</label>
              <select
                value={channelId}
                onChange={e => setChannelId(e.target.value)}
                className="w-full bg-zinc-800 border border-zinc-700 rounded-xl px-3 py-2 text-sm text-zinc-200 focus:outline-none focus:border-purple-500"
              >
                <option value="">— No Channel (Save Only) —</option>
                {channels.filter(c => c.platform === platform).map(c => (
                  <option key={c.id} value={c.id}>{c.name}</option>
                ))}
              </select>
            </div>
            <div>
              <label className="text-xs font-bold text-zinc-400 mb-2 block">Content Niche</label>
              <select
                value={niche}
                onChange={e => setNiche(e.target.value)}
                className="w-full bg-zinc-800 border border-zinc-700 rounded-xl px-3 py-2 text-sm text-zinc-200 focus:outline-none focus:border-purple-500"
              >
                {['general', 'gaming', 'story', 'motivation', 'money', 'cartoon', 'education', 'fitness'].map(n => (
                  <option key={n} value={n}>{n.charAt(0).toUpperCase() + n.slice(1)}</option>
                ))}
              </select>
            </div>
          </div>

          {/* Schedule */}
          <div>
            <label className="text-xs font-bold text-zinc-400 mb-2 block flex items-center gap-1.5">
              <Calendar className="w-3.5 h-3.5" /> Upload Schedule
            </label>
            <div className="grid grid-cols-2 sm:grid-cols-3 gap-2">
              {TIME_SLOTS.map(ts => (
                <button
                  key={ts.id}
                  onClick={() => setTimeSlot(ts.id)}
                  className={`p-2.5 rounded-xl border text-left transition-all ${
                    timeSlot === ts.id
                      ? 'border-purple-500 bg-purple-950/40 ring-1 ring-purple-500/30'
                      : 'border-zinc-700 bg-zinc-800/50 hover:border-zinc-600'
                  }`}
                >
                  <p className="text-xs font-bold text-zinc-200">{ts.label}</p>
                  <p className="text-[10px] text-zinc-500 mt-0.5">{ts.desc}</p>
                </button>
              ))}
            </div>
          </div>

          {error && (
            <div className="flex items-center gap-2 bg-red-950/40 border border-red-800/40 rounded-xl p-3 text-red-400 text-sm">
              <AlertCircle className="w-4 h-4 shrink-0" />
              {error}
            </div>
          )}
        </div>

        {/* Footer */}
        <div className="border-t border-zinc-800 p-6 flex items-center justify-between gap-4">
          <p className="text-xs text-zinc-500">
            {selectedIndices.length} clip{selectedIndices.length !== 1 ? 's' : ''} → Publisher
            {timeSlot !== 'immediate' ? ` (scheduled: ${TIME_SLOTS.find(t => t.id === timeSlot)?.label})` : ' (immediate)'}
          </p>
          <div className="flex gap-3">
            <button
              onClick={onClose}
              className="py-2.5 px-5 rounded-xl bg-zinc-800 text-zinc-300 text-sm font-medium hover:bg-zinc-700 transition-colors"
            >
              Cancel
            </button>
            <button
              onClick={handleSend}
              disabled={loading || selectedIndices.length === 0}
              className="py-2.5 px-6 rounded-xl bg-gradient-to-r from-purple-600 to-indigo-600 text-white text-sm font-bold hover:from-purple-500 hover:to-indigo-500 transition-all disabled:opacity-50 disabled:cursor-not-allowed flex items-center gap-2"
            >
              {loading ? (
                <><Loader2 className="w-4 h-4 animate-spin" /> Sending...</>
              ) : (
                <><Send className="w-4 h-4" /> Send to Publisher</>
              )}
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}

export default function ResultsGallery({ jobData, onReset }: Props) {
  const [showPublisherModal, setShowPublisherModal] = useState(false);
  const [clips, setClips] = useState<ClipMeta[]>(jobData.clips || []);
  const [editingClipIndex, setEditingClipIndex] = useState<number | null>(null);

  useEffect(() => {
    setClips(jobData.clips || []);
  }, [jobData.clips]);

  useEffect(() => {
    confetti({
      particleCount: 80,
      spread: 70,
      origin: { y: 0.6 },
    });
  }, []);

  const countMismatch = jobData.requested_count !== jobData.actual_count;

  return (
    <div className="max-w-6xl mx-auto space-y-10">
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
          setClips(prev =>
            prev.map((c, i) =>
              (c.clip_index ?? i + 1) === (updatedClip.clip_index ?? editingClipIndex)
                ? updatedClip
                : c
            )
          );
        }}
      />
      {showPublisherModal && (
        <SendToPublisherModal
          jobData={jobData}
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
