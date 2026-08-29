'use client';

import React from 'react';
import { JobStatusResponse, API_BASE_URL } from '@/lib/constants';
import { Download, Sparkles, CheckCircle2, ShieldCheck, Film, Trophy } from 'lucide-react';
import confetti from 'canvas-confetti';

interface Props {
  jobData: JobStatusResponse;
  onReset: () => void;
}

export default function ResultsGallery({ jobData, onReset }: Props) {
  React.useEffect(() => {
    confetti({
      particleCount: 80,
      spread: 70,
      origin: { y: 0.6 },
    });
  }, []);

  const countMismatch = jobData.requested_count !== jobData.actual_count;

  return (
    <div className="max-w-6xl mx-auto space-y-10">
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
              You requested up to {jobData.requested_count} clips — {jobData.actual_count} moments cleared the quality threshold (6/10+), so that's what was produced.
            </p>
          ) : (
            <p className="text-sm text-zinc-400">
              All requested moments met virality standards. Ready for TikTok, Reels & Shorts.
            </p>
          )}
        </div>

        {/* Zip Download Button */}
        {jobData.zip_download_url && (
          <a
            href={`${API_BASE_URL}${jobData.zip_download_url}`}
            download
            className="bg-gradient-to-r from-emerald-500 to-teal-600 hover:from-emerald-400 hover:to-teal-500 text-white font-extrabold px-8 py-4 rounded-2xl shadow-xl hover:shadow-emerald-500/25 transition duration-200 flex items-center gap-3 shrink-0"
          >
            <Download className="w-5 h-5" />
            Download All (.zip)
          </a>
        )}
      </div>

      {/* Grid of Vertical Video Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-8">
        {jobData.clips.map((clip, idx) => (
          <div
            key={clip.clip_id}
            className="bg-zinc-900 border border-zinc-800 rounded-3xl overflow-hidden shadow-2xl flex flex-col group hover:border-purple-500/50 transition duration-300"
          >
            {/* Vertical Video Player Preview (9:16 Aspect) */}
            <div className="relative aspect-[9/16] bg-black overflow-hidden">
              <video
                src={`${API_BASE_URL}${clip.download_url}`}
                controls
                className="w-full h-full object-cover"
                poster=""
              />
              <div className="absolute top-3 left-3 bg-black/70 backdrop-blur-md px-3 py-1 rounded-full text-xs font-bold text-zinc-200 border border-white/10 flex items-center gap-1.5">
                <Film className="w-3.5 h-3.5 text-purple-400" />
                Clip #{idx + 1}
              </div>
              <div className="absolute top-3 right-3 bg-purple-600/90 text-white px-3 py-1 rounded-full text-xs font-black shadow-lg flex items-center gap-1">
                <Trophy className="w-3.5 h-3.5 text-amber-300" />
                {clip.score}/10
              </div>
            </div>

            {/* Metadata & Actions */}
            <div className="p-6 flex-1 flex flex-col justify-between space-y-4">
              <div className="space-y-2">
                <h3 className="font-bold text-zinc-100 text-base line-clamp-1">{clip.title}</h3>
                <p className="text-xs text-purple-300 font-semibold bg-purple-950/50 border border-purple-800/40 p-2.5 rounded-xl">
                  Hook: &quot;{clip.hook_text}&quot;
                </p>
                <p className="text-xs text-zinc-400 leading-relaxed italic">{clip.reason}</p>
              </div>

              <div className="pt-2 border-t border-zinc-800/80 flex items-center justify-between">
                <span className="text-xs text-zinc-500 font-mono">{clip.duration} seconds</span>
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
