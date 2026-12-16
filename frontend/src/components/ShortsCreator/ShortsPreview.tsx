'use client';

import React, { useEffect, useState } from 'react';
import { Download, Calendar, CheckCircle2, Play, Sparkles, Send, Globe, Scissors } from 'lucide-react';
import { API_BASE_URL } from '@/lib/constants';
import { RenderedShortResult, scheduleBulkUpload } from '@/lib/shortsApi';
import VideoTimelineEditorModal from '@/components/VideoTimelineEditorModal';
import { VideoEditRenderResult } from '@/lib/studioApi';

interface ShortsPreviewProps {
  results: RenderedShortResult[];
  onReset: () => void;
  onGoToPublisher: () => void;
}

export function ShortsPreview({ results, onReset, onGoToPublisher }: ShortsPreviewProps) {
  const [items, setItems] = useState<RenderedShortResult[]>(results);
  const [editingVideoId, setEditingVideoId] = useState<string | null>(null);
  const [scheduledIds, setScheduledIds] = useState<string[]>([]);
  const [isScheduling, setIsScheduling] = useState(false);
  const [scheduleSuccess, setScheduleSuccess] = useState<string | null>(null);

  useEffect(() => {
    setItems(results);
  }, [results]);

  const handleScheduleVideo = async (video: RenderedShortResult) => {
    setIsScheduling(true);
    try {
      await scheduleBulkUpload([video.video_id], 'youtube', undefined, 'unlisted', 'daily_10pm');
      setScheduledIds((prev) => [...prev, video.video_id]);
      setScheduleSuccess(`Queued "${video.title}" for Daily 10:00 PM drop!`);
    } catch (err: any) {
      alert(err.message || 'Failed to schedule');
    } finally {
      setIsScheduling(false);
    }
  };

  const handleScheduleAll = async () => {
    setIsScheduling(true);
    try {
      const allIds = items.map((r) => r.video_id);
      await scheduleBulkUpload(allIds, 'youtube', undefined, 'unlisted', 'daily_10pm');
      setScheduledIds(allIds);
      setScheduleSuccess(`Queued all ${items.length} videos for scheduled bulk release!`);
    } catch (err: any) {
      alert(err.message || 'Failed to schedule all');
    } finally {
      setIsScheduling(false);
    }
  };

  return (
    <div className="w-full max-w-5xl mx-auto space-y-6">
      <VideoTimelineEditorModal
        isOpen={Boolean(editingVideoId)}
        onClose={() => setEditingVideoId(null)}
        target={editingVideoId ? { kind: 'video', videoId: editingVideoId } : null}
        onSaved={res => {
          const edited = res as VideoEditRenderResult;
          setItems(prev =>
            prev.map(v =>
              v.video_id === edited.video_id
                ? {
                    ...v,
                    title: edited.title,
                    hook_text: edited.hook_text,
                    duration: edited.duration,
                    video_url: edited.video_url,
                  }
                : v
            )
          );
        }}
      />
      {/* Top Banner */}
      <div className="bg-zinc-900/90 border border-zinc-800 rounded-3xl p-6 flex flex-col md:flex-row items-center justify-between gap-4 backdrop-blur-xl">
        <div className="flex items-center gap-3">
          <div className="w-12 h-12 rounded-2xl bg-gradient-to-tr from-emerald-500 to-teal-500 flex items-center justify-center shadow-lg shadow-emerald-500/20">
            <CheckCircle2 className="w-6 h-6 text-white" />
          </div>
          <div>
            <h2 className="text-lg font-bold text-white tracking-tight">Reels Rendered & Ready!</h2>
            <p className="text-xs text-zinc-400">
              High-retention 9:16 vertical shorts generated with voiceover, custom subtitles, and opening SFX.
            </p>
          </div>
        </div>

        <div className="flex items-center gap-3">
          <button
            onClick={onReset}
            className="px-4 py-2 rounded-xl bg-zinc-800 hover:bg-zinc-700 text-xs font-semibold text-zinc-200 transition-colors"
          >
            Create Another Reel
          </button>
          <button
            onClick={handleScheduleAll}
            disabled={isScheduling || scheduledIds.length === items.length}
            className="px-5 py-2.5 rounded-xl bg-gradient-to-r from-amber-500 to-rose-500 text-white text-xs font-bold shadow-lg shadow-rose-500/20 hover:opacity-95 transition-all flex items-center gap-2 disabled:opacity-50"
          >
            <Calendar className="w-3.5 h-3.5" />
            <span>Schedule All for Daily Drops (10 PM)</span>
          </button>
        </div>
      </div>

      {scheduleSuccess && (
        <div className="p-4 bg-emerald-500/10 border border-emerald-500/30 rounded-2xl text-xs text-emerald-400 flex items-center justify-between">
          <span>{scheduleSuccess}</span>
          <button
            onClick={onGoToPublisher}
            className="underline font-bold text-emerald-300 hover:text-white"
          >
            View Publishing Queue →
          </button>
        </div>
      )}

      {/* Videos Grid */}
      <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
        {items.map((video) => {
          const isScheduled = scheduledIds.includes(video.video_id);
          const fullVideoUrl = `${API_BASE_URL}${video.video_url}`;

          return (
            <div
              key={video.video_id}
              className="bg-zinc-900/80 border border-zinc-800 rounded-3xl p-5 flex flex-col justify-between backdrop-blur-md shadow-xl"
            >
              {/* Header Badge */}
              <div className="flex items-center justify-between mb-3">
                <div className="flex items-center gap-2">
                  <span className="text-xs px-2.5 py-1 rounded-md font-bold uppercase tracking-wider bg-amber-500/10 border border-amber-500/30 text-amber-400 flex items-center gap-1.5">
                    <Globe className="w-3 h-3" />
                    <span>{video.language === 'en' ? 'US English Reel' : 'Hindi Reel'}</span>
                  </span>
                  <span className="text-xs text-zinc-400 font-mono">
                    {Math.round(video.duration)}s
                  </span>
                </div>

                {video.hook_text && (
                  <span className="text-[11px] font-bold px-2 py-0.5 rounded bg-rose-500/10 text-rose-400 border border-rose-500/20">
                    🔥 {video.hook_text}
                  </span>
                )}
              </div>

              {/* Video Player */}
              <div className="relative aspect-[9/16] max-h-[480px] w-full bg-black rounded-2xl overflow-hidden border border-zinc-800/80 mx-auto shadow-inner flex items-center justify-center">
                <video
                  src={fullVideoUrl}
                  controls
                  playsInline
                  className="w-full h-full object-contain"
                />
              </div>

              {/* Title & Actions */}
              <div className="mt-4 space-y-3">
                <h4 className="text-xs font-bold text-white line-clamp-2 leading-relaxed">
                  {video.title}
                </h4>

                <div className="flex items-center gap-2 pt-2 border-t border-zinc-800/80">
                  <button
                    type="button"
                    onClick={() => setEditingVideoId(video.video_id)}
                    className="py-2 px-3 rounded-xl bg-zinc-800 hover:bg-amber-600/20 text-amber-300 border border-amber-500/40 text-xs font-bold flex items-center justify-center gap-1.5 transition-colors"
                    title="Trim, cut middle sections, or customize captions & filters"
                  >
                    <Scissors className="w-3.5 h-3.5" />
                    <span>Edit</span>
                  </button>

                  <a
                    href={fullVideoUrl}
                    download={video.filename}
                    className="flex-1 py-2 px-3 rounded-xl bg-zinc-800 hover:bg-zinc-700 text-white text-xs font-semibold flex items-center justify-center gap-1.5 transition-colors"
                  >
                    <Download className="w-3.5 h-3.5 text-amber-400" />
                    <span>Download MP4</span>
                  </a>

                  <button
                    onClick={() => handleScheduleVideo(video)}
                    disabled={isScheduled || isScheduling}
                    className={`flex-1 py-2 px-3 rounded-xl text-xs font-bold flex items-center justify-center gap-1.5 transition-all ${
                      isScheduled
                        ? 'bg-emerald-500/20 text-emerald-400 border border-emerald-500/30'
                        : 'bg-gradient-to-r from-amber-500 to-rose-500 text-white shadow-md shadow-rose-500/20 hover:opacity-95'
                    }`}
                  >
                    {isScheduled ? (
                      <>
                        <CheckCircle2 className="w-3.5 h-3.5 text-emerald-400" />
                        <span>Queued for 10 PM</span>
                      </>
                    ) : (
                      <>
                        <Calendar className="w-3.5 h-3.5" />
                        <span>Schedule Drop</span>
                      </>
                    )}
                  </button>
                </div>
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}
