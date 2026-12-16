'use client';

import React, { useState } from 'react';
import { Sparkles, Upload, Link, Wand2, Gamepad2, Eye, Compass, DollarSign, Film, Flame } from 'lucide-react';
import { API_BASE_URL } from '@/lib/constants';
import { generateShortsScript, GeneratedScriptResponse } from '@/lib/shortsApi';

interface ShortsCreatorFormProps {
  onScriptGenerated: (data: GeneratedScriptResponse) => void;
}

const NICHES = [
  {
    id: 'story',
    label: 'Story & Mystery',
    desc: 'Facto Madhu / Dylan style. Suspenseful commentary, delayed climax.',
    icon: Eye,
    color: 'from-amber-500 to-rose-500',
  },
  {
    id: 'gaming',
    label: 'Gaming & Clutches',
    desc: 'Adrenaline hype, clutch maneuvers, impossible gameplay & funny fails.',
    icon: Gamepad2,
    color: 'from-purple-500 to-indigo-500',
  },
  {
    id: 'motivation',
    label: 'Motivation & Mindset',
    desc: 'Stoic hard truths, discipline vs excuses, underdog triumph.',
    icon: Compass,
    color: 'from-blue-500 to-cyan-500',
  },
  {
    id: 'money',
    label: 'Money & Wealth',
    desc: 'Psychological wealth secrets, high-stakes finance & business power moves.',
    icon: DollarSign,
    color: 'from-emerald-500 to-teal-500',
  },
  {
    id: 'cartoon',
    label: 'Cartoon & Animation',
    desc: 'Witty, comical twists, expressive cartoon narration & parody.',
    icon: Film,
    color: 'from-pink-500 to-rose-500',
  },
  {
    id: 'general',
    label: 'General Viral',
    desc: 'Shocking curiosity gaps, mind-blowing facts & pattern interrupts.',
    icon: Flame,
    color: 'from-orange-500 to-amber-500',
  },
];

export function ShortsCreatorForm({ onScriptGenerated }: ShortsCreatorFormProps) {
  const [url, setUrl] = useState('');
  const [niche, setNiche] = useState('story');
  const [targetDuration, setTargetDuration] = useState(30);
  const [isUploading, setIsUploading] = useState(false);
  const [uploadedFileName, setUploadedFileName] = useState<string | null>(null);
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleFileUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;

    setIsUploading(true);
    setError(null);

    try {
      const formData = new FormData();
      formData.append('file', file);
      const res = await fetch(`${API_BASE_URL}/api/upload-video`, {
        method: 'POST',
        body: formData,
      });

      if (!res.ok) {
        const err = await res.json().catch(() => ({ detail: 'Failed to upload video' }));
        throw new Error(err.detail || 'Upload failed');
      }

      const data = await res.json();
      setUrl(data.video_path);
      setUploadedFileName(file.name);
    } catch (err: any) {
      setError(err.message || 'Video upload failed');
    } finally {
      setIsUploading(false);
    }
  };

  const handleGenerate = async (e: React.FormEvent) => {
    e.preventDefault();
    const cleanUrl = url.trim();
    if (!cleanUrl) {
      setError('Please provide a YouTube video link or upload a video file.');
      return;
    }

    setIsLoading(true);
    setError(null);

    try {
      const scriptData = await generateShortsScript(cleanUrl, niche, targetDuration);
      onScriptGenerated(scriptData);
    } catch (err: any) {
      const rawMsg = err.message || '';
      if (rawMsg.includes('Failed to fetch')) {
        setError('Could not connect to backend server. Please verify the backend is running at http://localhost:8000.');
      } else if (rawMsg.toLowerCase().includes('unavailable')) {
        setError('This video appears to be unavailable, deleted, or private on YouTube. Please double check the link for typos.');
      } else {
        setError(rawMsg || 'Failed to analyze video and generate storyline.');
      }
    } finally {
      setIsLoading(false);
    }
  };

  return (
    <div className="w-full max-w-4xl mx-auto bg-zinc-900/90 rounded-3xl border border-zinc-800 p-6 md:p-8 shadow-2xl backdrop-blur-xl">
      <div className="flex items-center gap-3 mb-6">
        <div className="w-10 h-10 rounded-xl bg-gradient-to-tr from-amber-500 to-rose-500 flex items-center justify-center shadow-lg shadow-rose-500/20">
          <Wand2 className="w-5 h-5 text-white" />
        </div>
        <div>
          <h2 className="text-xl font-bold text-white tracking-tight">AI Viral Shorts & Reels Studio</h2>
          <p className="text-xs text-zinc-400">
            Turns any raw video into a high-retention 9:16 Reel with custom hook, dual-language voiceover & SFX
          </p>
        </div>
      </div>

      <form onSubmit={handleGenerate} className="space-y-6">
        {/* Step 1: Video Input */}
        <div>
          <label className="block text-xs font-semibold text-zinc-300 uppercase tracking-wider mb-2">
            1. Source Video — Paste URL or Upload File
          </label>

          {/* Platform badges */}
          <div className="flex flex-wrap gap-1.5 mb-3">
            {[
              { label: 'YouTube', color: 'text-rose-400 bg-rose-500/10 border-rose-500/20' },
              { label: 'TikTok', color: 'text-pink-400 bg-pink-500/10 border-pink-500/20' },
              { label: 'Instagram', color: 'text-purple-400 bg-purple-500/10 border-purple-500/20' },
              { label: 'Kuaishou', color: 'text-orange-400 bg-orange-500/10 border-orange-500/20' },
              { label: 'Twitter/X', color: 'text-sky-400 bg-sky-500/10 border-sky-500/20' },
              { label: 'Facebook', color: 'text-blue-400 bg-blue-500/10 border-blue-500/20' },
            ].map((p) => (
              <span key={p.label} className={`px-2 py-0.5 rounded-full text-[10px] font-semibold border ${p.color}`}>
                {p.label}
              </span>
            ))}
          </div>

          <div className="flex flex-col sm:flex-row gap-3">
            <div className="relative flex-1">
              <Link className="absolute left-3.5 top-3.5 w-4 h-4 text-zinc-500" />
              <input
                type="text"
                value={url}
                onChange={(e) => {
                  setUrl(e.target.value);
                  setUploadedFileName(null);
                }}
                placeholder="YouTube, TikTok, Instagram, Kuaishou, Twitter/X link..."
                className="w-full bg-zinc-950 border border-zinc-800 rounded-xl pl-10 pr-4 py-2.5 text-sm text-white placeholder-zinc-500 focus:outline-none focus:border-amber-500 transition-colors"
              />
            </div>
            <label className="cursor-pointer flex items-center justify-center gap-2 px-4 py-2.5 bg-zinc-800 hover:bg-zinc-700 text-white rounded-xl text-sm font-medium transition-colors border border-zinc-700">
              <Upload className="w-4 h-4 text-amber-400" />
              <span>{isUploading ? 'Uploading...' : 'Upload Video File'}</span>
              <input
                type="file"
                accept="video/*"
                onChange={handleFileUpload}
                disabled={isUploading}
                className="hidden"
              />
            </label>
          </div>

          {uploadedFileName && (
            <p className="mt-2 text-xs text-emerald-400 flex items-center gap-1.5">
              <span>✓ Uploaded:</span>
              <span className="font-semibold text-zinc-200">{uploadedFileName}</span>
            </p>
          )}
        </div>

        {/* Step 2: Niche Selector */}
        <div>
          <label className="block text-xs font-semibold text-zinc-300 uppercase tracking-wider mb-2">
            2. Choose Reel Theme / Channel Niche
          </label>
          <div className="grid grid-cols-2 md:grid-cols-3 gap-3">
            {NICHES.map((item) => {
              const Icon = item.icon;
              const isSelected = niche === item.id;
              return (
                <button
                  key={item.id}
                  type="button"
                  onClick={() => setNiche(item.id)}
                  className={`flex flex-col text-left p-3.5 rounded-2xl border transition-all duration-200 ${
                    isSelected
                      ? 'bg-zinc-800/90 border-amber-500/80 shadow-lg shadow-amber-500/10'
                      : 'bg-zinc-950/60 border-zinc-800/80 hover:bg-zinc-900 hover:border-zinc-700'
                  }`}
                >
                  <div className="flex items-center gap-2 mb-1.5">
                    <div
                      className={`w-7 h-7 rounded-lg bg-gradient-to-tr ${item.color} flex items-center justify-center shadow-sm`}
                    >
                      <Icon className="w-3.5 h-3.5 text-white" />
                    </div>
                    <span className="text-xs font-bold text-white">{item.label}</span>
                  </div>
                  <p className="text-[11px] text-zinc-400 leading-tight">{item.desc}</p>
                </button>
              );
            })}
          </div>
        </div>

        {/* Step 3: Target Duration Slider */}
        <div className="bg-zinc-950/60 border border-zinc-800/80 rounded-2xl p-4">
          <div className="flex items-center justify-between mb-2">
            <label className="text-xs font-semibold text-zinc-300 uppercase tracking-wider">
              Target Duration
            </label>
            <span className="text-xs font-bold text-amber-400 px-2 py-0.5 rounded-md bg-amber-500/10 border border-amber-500/20">
              {targetDuration} Seconds
            </span>
          </div>
          <input
            type="range"
            min={15}
            max={60}
            step={5}
            value={targetDuration}
            onChange={(e) => setTargetDuration(Number(e.target.value))}
            className="w-full h-1.5 bg-zinc-800 rounded-lg appearance-none cursor-pointer accent-amber-500"
          />
          <div className="flex justify-between text-[10px] text-zinc-500 mt-1">
            <span>15s (Snappy TikTok)</span>
            <span>30s (Recommended Viral Sweetspot)</span>
            <span>60s (Deep Storytelling)</span>
          </div>
        </div>

        {/* Error Alert */}
        {error && (
          <div className="p-3.5 bg-rose-500/10 border border-rose-500/30 rounded-xl text-xs text-rose-400">
            {error}
          </div>
        )}

        {/* Submit Action */}
        <button
          type="submit"
          disabled={isLoading || isUploading}
          className="w-full py-3.5 px-6 rounded-2xl bg-gradient-to-r from-amber-500 via-rose-500 to-violet-600 text-white font-bold text-sm shadow-xl shadow-rose-500/25 hover:opacity-95 active:scale-[0.99] transition-all duration-150 flex items-center justify-center gap-2.5 disabled:opacity-50"
        >
          {isLoading ? (
            <>
              <div className="w-4 h-4 border-2 border-white/30 border-t-white rounded-full animate-spin" />
              <span>Analyzing Video Keyframes & Writing Viral Storyline...</span>
            </>
          ) : (
            <>
              <Sparkles className="w-4 h-4" />
              <span>Analyze Video & Generate Viral Storyline</span>
            </>
          )}
        </button>
      </form>
    </div>
  );
}
