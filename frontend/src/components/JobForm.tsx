'use client';

import React from 'react';
import { SUBTITLE_STYLES, COLOR_FILTERS, VIDEO_QUALITIES, PLAYBACK_SPEEDS, PlaybackSpeed, JobParams, API_BASE_URL } from '@/lib/constants';
import { inspectSourceQuality } from '@/lib/api';
import { uploadThumbnail } from '@/lib/studioApi';
import { Sparkles, Sliders, Play, Video, Wand2, ShieldAlert, Cpu, UploadCloud, FileVideo, CheckCircle2, Loader2, Gauge, Image as ImageIcon, X, Zap } from 'lucide-react';

interface Props {
  onSubmit: (params: JobParams) => void;
  isLoading: boolean;
}

export default function JobForm({ onSubmit, isLoading }: Props) {
  const [url, setUrl] = React.useState('');
  const [isUploading, setIsUploading] = React.useState(false);
  const [uploadedFileName, setUploadedFileName] = React.useState<string | null>(null);
  const [uploadError, setUploadError] = React.useState<string | null>(null);
  const fileInputRef = React.useRef<HTMLInputElement>(null);

  const [clipCount, setClipCount] = React.useState(10);
  const [minLen, setMinLen] = React.useState(15);
  const [maxLen, setMaxLen] = React.useState(60);
  const [aiProvider, setAiProvider] = React.useState('groq');
  const [videoQuality, setVideoQuality] = React.useState('1080p');
  const [renderSpeed, setRenderSpeed] = React.useState<PlaybackSpeed>(1);
  const [subtitleStyle, setSubtitleStyle] = React.useState('editorial_bold');
  const [styleCategory, setStyleCategory] = React.useState('All');
  const [editVibe, setEditVibe] = React.useState('viral');
  const [zoomIntensity, setZoomIntensity] = React.useState('subtle');
  const [sfxIntensity, setSfxIntensity] = React.useState('light');
  const [brollIntensity, setBrollIntensity] = React.useState('off');
  const [autoCleanAudio, setAutoCleanAudio] = React.useState(true);
  const [showAdvanced, setShowAdvanced] = React.useState(false);
  const [colorFilter, setColorFilter] = React.useState('none');
  const [captionLanguage, setCaptionLanguage] = React.useState('hinglish');
  const [captionPrompt, setCaptionPrompt] = React.useState('');
  const [autoReframe, setAutoReframe] = React.useState(true);
  const [reviewBeforeRender, setReviewBeforeRender] = React.useState(false);
  const [endCardThumbPath, setEndCardThumbPath] = React.useState<string | null>(null);
  const [endCardThumbUrl, setEndCardThumbUrl] = React.useState<string | null>(null);
  const [endCardDuration, setEndCardDuration] = React.useState<number>(5);
  const [isUploadingThumb, setIsUploadingThumb] = React.useState(false);
  const [qualityCheck, setQualityCheck] = React.useState<null | {
    title: string;
    height: number;
    best_quality: string;
  }>(null);
  const [isCheckingQuality, setIsCheckingQuality] = React.useState(false);

  const submitWithSelectedQuality = (finalQuality: string) => {
    const params: JobParams = {
      url: url.trim(),
      clip_count: clipCount,
      min_len: minLen,
      max_len: maxLen,
      ai_provider: aiProvider,
      video_quality: finalQuality,
      speed: renderSpeed,
      subtitle_style: subtitleStyle,
      color_filter: colorFilter,
      auto_reframe: autoReframe,
      language: captionLanguage,
      caption_prompt: captionPrompt.trim(),
      review_before_render: reviewBeforeRender,
      end_card_thumbnail: endCardThumbPath,
      end_card_duration: endCardDuration,
      zoom_intensity: zoomIntensity,
      sfx_intensity: sfxIntensity,
      broll_intensity: brollIntensity,
      auto_clean_audio: autoCleanAudio,
      edit_vibe: editVibe,
    };

    setVideoQuality(finalQuality);
    setQualityCheck(null);
    onSubmit(params);
  };

  const handleThumbUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setIsUploadingThumb(true);
    try {
      const res = await uploadThumbnail(file);
      setEndCardThumbPath(res.thumbnail_path);
      setEndCardThumbUrl(`${API_BASE_URL}${res.thumbnail_url}`);
    } catch (err: unknown) {
      setUploadError(err instanceof Error ? err.message : 'Thumbnail upload failed');
    } finally {
      setIsUploadingThumb(false);
    }
  };

  const handleFileUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;

    setIsUploading(true);
    setUploadError(null);
    setUploadedFileName(file.name);

    try {
      const formData = new FormData();
      formData.append('file', file);

      const res = await fetch(`${API_BASE_URL}/api/upload-video`, {
        method: 'POST',
        body: formData,
      });

      if (!res.ok) {
        const errData = await res.json().catch(() => ({}));
        throw new Error(errData.detail || 'Failed to upload video');
      }

      const data = await res.json();
      setUrl(data.video_path);
    } catch (err: any) {
      setUploadError(err.message || 'Video upload failed');
      setUploadedFileName(null);
    } finally {
      setIsUploading(false);
    }
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    const trimmedUrl = url.trim();
    if (!trimmedUrl) return;

    if (videoQuality === '4k') {
      try {
        setIsCheckingQuality(true);
        const sourceQuality = await inspectSourceQuality(trimmedUrl);

        if (!sourceQuality.is_true_4k) {
          setQualityCheck({
            title: sourceQuality.title || 'This source',
            height: sourceQuality.height || 0,
            best_quality: sourceQuality.best_quality || 'unknown',
          });
          return;
        }
      } catch (err) {
        console.warn('Source quality check failed, continuing with requested 4K setting:', err);
      } finally {
        setIsCheckingQuality(false);
      }
    }

    submitWithSelectedQuality(videoQuality);
  };

  const selectedStyleObj =
    SUBTITLE_STYLES.find((s) => s.id === subtitleStyle) || SUBTITLE_STYLES[0];
  const previewWords = selectedStyleObj.sampleText.split(' ');
  const previewFilterCss =
    colorFilter === 'vibrant'
      ? 'saturate(1.35) contrast(1.08)'
      : colorFilter === 'warm'
      ? 'sepia(0.2) saturate(1.2)'
      : colorFilter === 'cool'
      ? 'hue-rotate(12deg) saturate(1.1)'
      : colorFilter === 'moody_bw'
      ? 'grayscale(1) contrast(1.2)'
      : 'none';

  return (
    <form onSubmit={handleSubmit} className="space-y-6 max-w-6xl mx-auto">
      {/* 50/50 Live Phone Workbench (Exact Concept F) */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-8 items-center">
        {/* LEFT COLUMN: Pure White Studio Card */}
        <div className="lg:col-span-7 bg-white rounded-3xl border border-black/10 p-6 shadow-sm space-y-5 text-[#18181B]">
          <div className="flex items-center justify-between">
            <span className="font-extrabold text-base tracking-tight">
              clip<span className="text-amber-700 italic font-semibold">studio</span>
            </span>
            <span className="text-[11px] font-semibold px-3 py-1 rounded-full bg-stone-100 text-stone-700 border border-black/5">
              Live Style Preview →
            </span>
          </div>

          {/* URL + Upload MP4 Row */}
          <div className="space-y-2">
            <input
              type="file"
              ref={fileInputRef}
              onChange={handleFileUpload}
              accept="video/mp4,video/x-m4v,video/mkv,video/quicktime,video/webm"
              className="hidden"
            />
            <div className="flex flex-col sm:flex-row gap-2">
              <div className="relative flex-1">
                <Video className="absolute left-3.5 top-1/2 -translate-y-1/2 text-stone-400 w-4 h-4" />
                <input
                  type="text"
                  required
                  placeholder="https://youtube.com/watch?v=... or upload MP4"
                  value={url}
                  onChange={(e) => {
                    setUrl(e.target.value);
                    setUploadedFileName(null);
                  }}
                  className="w-full rounded-xl border border-stone-200 pl-10 pr-3 py-2.5 text-xs bg-[#FAF9F6] text-stone-900 placeholder-stone-400 focus:outline-none focus:border-stone-900"
                />
              </div>
              <button
                type="button"
                onClick={() => fileInputRef.current?.click()}
                disabled={isUploading}
                className="px-4 py-2.5 rounded-xl bg-stone-100 hover:bg-stone-200 text-[#18181B] border border-black/10 text-xs font-bold transition flex items-center justify-center gap-1.5 shrink-0"
              >
                {isUploading ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <UploadCloud className="w-3.5 h-3.5" />}
                {isUploading ? 'Uploading...' : 'Upload MP4'}
              </button>
            </div>

          {qualityCheck && (
            <div className="rounded-2xl border border-amber-500/50 bg-amber-950/30 p-4 text-sm text-amber-100">
              <div className="flex items-start gap-3">
                <ShieldAlert className="w-5 h-5 text-amber-300 mt-0.5 shrink-0" />
                <div className="space-y-2">
                  <div>
                    <div className="font-bold text-amber-200">4K source check warning</div>
                    <div>
                      You requested 4K, but <span className="font-semibold">{qualityCheck.title}</span> is only <span className="font-semibold">{qualityCheck.best_quality}</span> ({qualityCheck.height}px).
                    </div>
                  </div>
                  <div className="text-amber-100/90">
                    This means the source is not truly 4K, so the app would be upscaling it to 4K instead of downloading a native 2160p source.
                  </div>
                  <div className="flex flex-wrap gap-2 pt-1">
                    <button
                      type="button"
                      onClick={() => submitWithSelectedQuality('4k')}
                      className="bg-amber-500 hover:bg-amber-400 text-zinc-950 font-bold px-4 py-2 rounded-lg text-xs"
                    >
                      Continue with 4K upscale
                    </button>
                    <button
                      type="button"
                      onClick={() => {
                        setQualityCheck(null);
                        setVideoQuality('best');
                        submitWithSelectedQuality('best');
                      }}
                      className="bg-zinc-800 hover:bg-zinc-700 text-zinc-100 font-semibold px-4 py-2 rounded-lg text-xs border border-zinc-700"
                    >
                      Use highest quality YouTube gives
                    </button>
                    <button
                      type="button"
                      onClick={() => setQualityCheck(null)}
                      className="bg-transparent text-amber-100 hover:text-white px-2 py-2 rounded-lg text-xs underline underline-offset-4"
                    >
                      Cancel
                    </button>
                  </div>
                </div>
              </div>
            </div>
          )}

          {uploadedFileName && (
            <div className="flex items-center gap-2 text-xs text-emerald-400 bg-emerald-950/40 border border-emerald-800/40 px-3 py-2 rounded-xl">
              <CheckCircle2 className="w-4 h-4 shrink-0" />
              <span>Loaded uploaded file: <strong>{uploadedFileName}</strong></span>
            </div>
          )}

          {uploadError && (
            <div className="text-xs text-red-400 bg-red-950/40 border border-red-800/40 px-3 py-2 rounded-xl">
              {uploadError}
            </div>
          )}

          {/* Quick Demo Video Presets */}
          <div className="flex items-center gap-2 pt-1 text-xs text-zinc-400">
            <span className="font-medium text-zinc-500">Quick Samples:</span>
            <button
              type="button"
              onClick={() => {
                setUrl('https://www.youtube.com/watch?v=UF8uR6Z6KLc');
                setUploadedFileName(null);
              }}
              className="px-2.5 py-1 rounded-lg bg-zinc-800/80 hover:bg-purple-900/50 hover:text-purple-300 border border-zinc-700/50 transition text-zinc-300"
            >
              🎬 Short Tech Demo (15s)
            </button>
            <button
              type="button"
              onClick={() => {
                setUrl('https://www.youtube.com/watch?v=L_LUpnjgPso');
                setUploadedFileName(null);
              }}
              className="px-2.5 py-1 rounded-lg bg-zinc-800/80 hover:bg-pink-900/50 hover:text-pink-300 border border-zinc-700/50 transition text-zinc-300"
            >
              🎙️ Steve Jobs Speech
            </button>
          </div>
          </div>

          {/* Caption Style Pills + Compact 9:16 Visual Strip */}
          <div className="space-y-2.5">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <span className="text-[11px] font-bold text-gray-500 uppercase tracking-wider">Caption Style</span>
              <div className="flex flex-wrap gap-1">
                {['All', 'Popular', 'Hinglish & Desi', 'Impact', 'Neon & FX', 'Minimal'].map((cat) => (
                  <button
                    key={cat}
                    type="button"
                    onClick={() => setStyleCategory(cat)}
                    className={`px-2 py-0.5 rounded-full text-[10px] font-semibold transition-all ${
                      styleCategory === cat
                        ? 'bg-gray-900 text-white'
                        : 'bg-gray-100 text-gray-600 hover:bg-gray-200'
                    }`}
                  >
                    {cat}
                  </button>
                ))}
              </div>
            </div>

            <div className="flex flex-wrap gap-1.5">
              {SUBTITLE_STYLES.filter((s) => styleCategory === 'All' || s.category === styleCategory).map((style) => {
                const isSelected = subtitleStyle === style.id;
                return (
                  <button
                    key={style.id}
                    type="button"
                    onClick={() => setSubtitleStyle(style.id)}
                    style={{ fontFamily: style.fontFamily }}
                    className={`px-3 py-1.5 rounded-xl text-xs font-bold transition-all border ${
                      isSelected
                        ? 'bg-[#18181B] text-white border-[#18181B] shadow-sm'
                        : 'bg-[#FAF9F6] text-stone-700 border-stone-200 hover:border-stone-400'
                    }`}
                  >
                    {style.name}
                  </button>
                );
              })}
            </div>
          </div>

          {/* 3 Clean Auto-Edit Dial Boxes + Clean Audio Toggle */}
          <div className="space-y-2.5">
            <div className="grid grid-cols-3 gap-2 text-xs">
              <div className="p-2.5 rounded-xl bg-gray-50 border border-gray-200">
                <div className="text-[10px] text-gray-500 font-semibold">Zooms</div>
                <select
                  value={zoomIntensity}
                  onChange={(e) => setZoomIntensity(e.target.value)}
                  className="w-full bg-transparent font-bold text-gray-900 focus:outline-none mt-0.5"
                >
                  <option value="off">Off</option>
                  <option value="subtle">Subtle</option>
                  <option value="dynamic">Dynamic</option>
                </select>
              </div>
              <div className="p-2.5 rounded-xl bg-gray-50 border border-gray-200">
                <div className="text-[10px] text-gray-500 font-semibold">SFX</div>
                <select
                  value={sfxIntensity}
                  onChange={(e) => setSfxIntensity(e.target.value)}
                  className="w-full bg-transparent font-bold text-gray-900 focus:outline-none mt-0.5"
                >
                  <option value="off">Off</option>
                  <option value="light">Light</option>
                  <option value="viral">Viral</option>
                </select>
              </div>
              <div className="p-2.5 rounded-xl bg-gray-50 border border-gray-200">
                <div className="text-[10px] text-gray-500 font-semibold">B-Roll</div>
                <select
                  value={brollIntensity}
                  onChange={(e) => setBrollIntensity(e.target.value)}
                  className="w-full bg-transparent font-bold text-gray-900 focus:outline-none mt-0.5"
                >
                  <option value="off">Off</option>
                  <option value="balanced">Balanced</option>
                  <option value="frequent">Frequent</option>
                </select>
              </div>
            </div>

            <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
              <label className="flex items-center gap-2 cursor-pointer text-gray-700 font-semibold">
                <input
                  type="checkbox"
                  checked={autoCleanAudio}
                  onChange={(e) => setAutoCleanAudio(e.target.checked)}
                  className="accent-[#4F46E5] w-4 h-4"
                />
                Auto-Clean Audio (Cut Silences &amp; Fillers)
              </label>
              <select
                value={editVibe}
                onChange={(e) => setEditVibe(e.target.value)}
                className="bg-gray-50 border border-gray-200 rounded-lg px-2.5 py-1 text-xs font-semibold text-gray-700"
              >
                <option value="viral">Vibe: Viral Reels</option>
                <option value="educate">Vibe: Educator</option>
                <option value="podcast">Vibe: Podcast</option>
                <option value="story">Vibe: Storytelling</option>
              </select>
            </div>
          </div>

          <button
            type="submit"
            disabled={isLoading || isUploading || !url.trim() || isCheckingQuality}
            className="w-full py-3.5 rounded-xl bg-gray-900 hover:bg-black text-white text-xs font-bold transition disabled:opacity-40 shadow-md"
          >
            {isLoading || isCheckingQuality ? 'Starting 7-Layer AI Director...' : 'Generate 7-Layer Clips →'}
          </button>
        </div>

        {/* RIGHT COLUMN: 3D Levitating 9:16 Phone Mockup */}
        <div className="lg:col-span-5 flex flex-col items-center justify-center py-4">
          <div className="relative flex flex-col items-center">
            {/* 3D Floating Phone Body */}
            <div
              className="anim-phone-float w-60 aspect-[9/16] rounded-[36px] p-[5px] relative"
              style={{
                background: 'linear-gradient(145deg, #3f3f46 0%, #18181b 50%, #09090b 100%)',
                boxShadow:
                  '16px 24px 48px -12px rgba(24, 24, 27, 0.45), -2px -2px 10px rgba(255,255,255,0.25) inset',
              }}
            >
              {/* Inner Screen */}
              <div
                className="w-full h-full rounded-[31px] p-4 flex flex-col justify-between relative overflow-hidden border border-white/10"
                style={{
                  background: 'linear-gradient(170deg, #1e293b 0%, #09090b 75%, #000000 100%)',
                  filter: previewFilterCss,
                }}
              >
                {/* Glass Sheen */}
                <div
                  className="pointer-events-none absolute inset-0 opacity-20"
                  style={{
                    background: 'linear-gradient(120deg, rgba(255,255,255,0.35) 0%, transparent 40%)',
                  }}
                />

                {/* Top Dynamic Island + Badges */}
                <div className="space-y-2.5 relative z-10">
                  <div className="w-16 h-3.5 rounded-full bg-black/90 mx-auto border border-white/10" />
                  <div className="flex justify-between items-center text-[10px] text-white/80">
                    <span className="px-2 py-0.5 rounded-full bg-white/10 font-semibold">
                      {videoQuality.toUpperCase()} · {renderSpeed}x
                    </span>
                    <span className="px-2 py-0.5 rounded-full bg-emerald-500/20 text-emerald-300 font-bold">
                      {captionLanguage === 'hinglish' ? 'Hinglish' : captionLanguage.toUpperCase()}
                    </span>
                  </div>
                </div>

                {/* Live Animated Caption */}
                <div className="text-center space-y-1 pb-6 mt-auto relative z-10">
                  <span
                    className="inline-block font-black text-xl uppercase anim-word-pop"
                    style={{
                      fontFamily: selectedStyleObj.fontFamily,
                      color: selectedStyleObj.highlightColor,
                      backgroundColor: selectedStyleObj.id === 'active_box' ? '#18181B' : 'transparent',
                      padding: selectedStyleObj.id === 'active_box' ? '2px 10px' : '0px',
                      borderRadius: 8,
                      textShadow: '0 3px 8px #000',
                    }}
                  >
                    {previewWords[0]}
                  </span>
                  {previewWords.length > 1 && (
                    <div
                      className="font-black text-lg uppercase text-white"
                      style={{ fontFamily: selectedStyleObj.fontFamily, textShadow: '0 3px 8px #000' }}
                    >
                      {previewWords.slice(1).join(' ')}
                    </div>
                  )}
                </div>
              </div>
            </div>

            {/* Soft Floating Floor Shadow */}
            <div className="anim-shadow-float w-44 h-5 rounded-full bg-black blur-xl mt-4" />
          </div>

          <span className="text-[11px] text-stone-500 mt-2 font-medium">
            Instant 9:16 Live Style Preview ({selectedStyleObj.name})
          </span>
        </div>
      </div>

      {/* Subtle Compact Settings Trigger Pill */}
      <div className="space-y-4">
        <div className="flex justify-center">
          <button
            type="button"
            onClick={() => setShowAdvanced((v) => !v)}
            className="inline-flex items-center gap-2 rounded-full bg-white hover:bg-stone-100 border border-black/10 px-4 py-1.5 text-[11px] font-semibold text-stone-600 hover:text-[#18181B] shadow-sm transition"
          >
            <Sliders className="w-3.5 h-3.5 text-stone-500" />
            <span>
              Settings: {clipCount} clips · {minLen}–{maxLen}s · {videoQuality.toUpperCase()} · {aiProvider.toUpperCase()}
            </span>
            <span className="font-bold text-[#18181B]">{showAdvanced ? '▲' : '▼'}</span>
          </button>
        </div>

        {showAdvanced && (
          <div className="bg-white text-[#18181B] rounded-3xl p-5 sm:p-6 space-y-6 border border-black/10 shadow-sm">

      {/* Quality Warning Callout */}
      <div className="bg-[#FAF9F6] border border-stone-200 rounded-xl p-4 flex items-start gap-3 text-stone-700 text-sm">
        <ShieldAlert className="w-5 h-5 text-[#18181B] shrink-0 mt-0.5" />
        <div>
          <span className="font-semibold text-[#18181B]">Quality Over Quantity Principle:</span> The clip count below acts as a <span className="underline decoration-purple-400">ceiling limit</span>, not a forced target. The AI will only output clips that score 6/10 or higher for viral potential and standalone context.
        </div>
      </div>

      {/* AI Model Provider Selection */}
      <div className="space-y-3">
        <div className="flex items-center justify-between">
          <label className="text-sm font-bold text-[#18181B] flex items-center gap-2">
            <Cpu className="w-4 h-4 text-[#18181B]" />
            AI Hook & Clip Selection Engine
          </label>
          <span className="text-xs text-stone-500 font-mono">Multi-Provider with Auto-Fallback</span>
        </div>
        <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
          <button
            type="button"
            onClick={() => setAiProvider('groq')}
            className={`p-4 rounded-xl border text-left transition-all relative ${
              aiProvider === 'groq'
                ? 'border-[#18181B] bg-stone-100 ring-1 ring-[#18181B]'
                : 'border-stone-200 bg-[#FAF9F6] hover:border-stone-400'
            }`}
          >
            <div className="flex items-center justify-between mb-1.5">
              <span className="font-bold text-sm text-[#18181B] flex items-center gap-1.5">
                ⚡ Groq Engine
              </span>
              <span className="text-[10px] bg-purple-500/20 text-[#18181B] border border-purple-500/40 px-1.5 py-0.5 rounded font-mono">
                Ultra-Fast
              </span>
            </div>
            <p className="text-xs text-stone-500 leading-relaxed">
              Qwen 27B / Llama 70B for instant analysis & ultra-low latency selection.
            </p>
          </button>

          <button
            type="button"
            onClick={() => setAiProvider('gemini')}
            className={`p-4 rounded-xl border text-left transition-all relative ${
              aiProvider === 'gemini'
                ? 'border-pink-500 bg-pink-950/20 ring-2 ring-pink-500/40 shadow-lg shadow-pink-500/10'
                : 'border-stone-200 bg-[#FAF9F6] hover:border-stone-400'
            }`}
          >
            <div className="flex items-center justify-between mb-1.5">
              <span className="font-bold text-sm text-[#18181B] flex items-center gap-1.5">
                ✨ Google Gemini
              </span>
              <span className="text-[10px] bg-pink-500/20 text-[#18181B] border border-pink-500/40 px-1.5 py-0.5 rounded font-mono">
                High Virality
              </span>
            </div>
            <p className="text-xs text-stone-500 leading-relaxed">
              Gemini 2.5 Flash for deep storytelling extraction & punchy viral titles.
            </p>
          </button>

          <button
            type="button"
            onClick={() => setAiProvider('auto')}
            className={`p-4 rounded-xl border text-left transition-all relative ${
              aiProvider === 'auto'
                ? 'border-[#18181B] bg-stone-100 ring-1 ring-[#18181B] shadow-lg shadow-amber-500/10'
                : 'border-stone-200 bg-[#FAF9F6] hover:border-stone-400'
            }`}
          >
            <div className="flex items-center justify-between mb-1.5">
              <span className="font-bold text-sm text-[#18181B] flex items-center gap-1.5">
                🤖 Auto-Select
              </span>
              <span className="text-[10px] bg-amber-500/20 text-[#18181B] border border-amber-500/40 px-1.5 py-0.5 rounded font-mono">
                Smart Router
              </span>
            </div>
            <p className="text-xs text-stone-500 leading-relaxed">
              Dynamically routes to available keys with seamless cross-fallback.
            </p>
          </button>
        </div>
      </div>

      {/* Video Quality & Download Resolution */}
      <div className="space-y-3">
        <div className="flex items-center justify-between">
          <label className="text-sm font-bold text-[#18181B] flex items-center gap-2">
            <Gauge className="w-4 h-4 text-[#18181B]" />
            Video Download Quality & Resolution
          </label>
          <span className="text-xs text-stone-500 font-mono">100% Free • yt-dlp & FFmpeg UHD</span>
        </div>
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
          {VIDEO_QUALITIES.map((q) => {
            const isSelected = videoQuality === q.id;
            return (
              <button
                type="button"
                key={q.id}
                onClick={() => setVideoQuality(q.id)}
                className={`p-4 rounded-xl border text-left transition-all relative ${
                  isSelected
                    ? 'border-[#18181B] bg-stone-100 ring-1 ring-[#18181B]'
                    : 'border-stone-200 bg-[#FAF9F6] hover:border-stone-400'
                }`}
              >
                <div className="flex items-center justify-between mb-1.5">
                  <span className="font-bold text-sm text-[#18181B] flex items-center gap-1.5">
                    {q.emoji} {q.name}
                  </span>
                  <span
                    className={`text-[10px] px-1.5 py-0.5 rounded font-mono ${
                      q.id === '4k'
                        ? 'bg-pink-500/20 text-[#18181B] border border-pink-500/40'
                        : q.id === '1080p'
                        ? 'bg-purple-500/20 text-[#18181B] border border-purple-500/40'
                        : 'bg-stone-300 text-stone-500 border border-zinc-700'
                    }`}
                  >
                    {q.badge}
                  </span>
                </div>
                <p className="text-xs text-stone-500 leading-relaxed">{q.desc}</p>
              </button>
            );
          })}
        </div>
      </div>

      {/* Sliders Grid */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-6 bg-[#FAF9F6] border border-stone-200 rounded-2xl p-6 shadow-xl">
        {/* Clip Count Slider */}
        <div className="space-y-3">
          <div className="flex justify-between items-center">
            <label className="text-sm font-medium text-[#18181B] flex items-center gap-2">
              <Sliders className="w-4 h-4 text-[#18181B]" />
              Clip Count Target
            </label>
            <div className="flex items-center gap-2">
              <input
                type="number"
                min={1}
                max={80}
                value={clipCount}
                onChange={(e) => {
                  const val = Math.min(80, Math.max(1, Number(e.target.value) || 1));
                  setClipCount(val);
                }}
                className="w-16 bg-zinc-950 border border-purple-700/60 rounded-lg px-2 py-0.5 text-center text-sm font-bold text-[#18181B] focus:outline-none focus:ring-1 focus:ring-purple-500"
              />
              <span className="text-xs text-stone-500 font-medium">clips</span>
            </div>
          </div>
          <input
            type="range"
            min={1}
            max={80}
            value={clipCount}
            onChange={(e) => setClipCount(Number(e.target.value))}
            className="w-full accent-[#18181B] bg-stone-300 rounded-lg cursor-pointer h-2"
          />
          {/* Quick preset buttons */}
          <div className="flex items-center justify-between gap-1 pt-1">
            <span className="text-[11px] text-stone-500">Quick Picks:</span>
            <div className="flex items-center gap-1.5">
              {[5, 10, 20, 40, 60, 80].map((num) => (
                <button
                  key={num}
                  type="button"
                  onClick={() => setClipCount(num)}
                  className={`text-[11px] px-2 py-0.5 rounded-md border transition-all ${
                    clipCount === num
                      ? 'bg-[#18181B] text-white border-purple-500 font-bold'
                      : 'bg-stone-300/80 text-stone-500 border-zinc-700/60 hover:text-[#18181B] hover:bg-zinc-700'
                  }`}
                >
                  {num}
                </button>
              ))}
            </div>
          </div>
          <p className="text-xs text-stone-500">Generate anywhere from 1 to 80 viral clips in one go</p>
        </div>

        {/* Initial Render Speed */}
        <div className="space-y-3">
          <div className="flex justify-between items-center">
            <label className="text-sm font-medium text-[#18181B] flex items-center gap-2">
              <Gauge className="w-4 h-4 text-[#18181B]" />
              Render Speed
            </label>
            <span className="bg-amber-900/60 text-[#18181B] font-bold px-3 py-1 rounded-full text-xs border border-amber-700/50">
              {renderSpeed}x
            </span>
          </div>
          <div className="grid grid-cols-3 gap-1.5">
            {PLAYBACK_SPEEDS.map((speed) => (
              <button
                key={speed}
                type="button"
                onClick={() => setRenderSpeed(speed)}
                className={`py-2 px-1 rounded-xl text-xs font-bold transition-all border text-center ${
                  renderSpeed === speed
                    ? 'border-amber-500 bg-amber-500/20 text-[#18181B] ring-1 ring-amber-500/50'
                    : 'border-zinc-700 hover:border-zinc-600 bg-stone-300/50 text-stone-500 hover:text-[#18181B]'
                }`}
              >
                {speed}x
              </button>
            ))}
          </div>
          <p className="text-xs text-stone-500">Applies to the first render for every generated clip</p>
        </div>

        {/* Clip Duration Range */}
        <div className="space-y-3">
          <div className="flex justify-between items-center">
            <label className="text-sm font-medium text-[#18181B] flex items-center gap-2">
              <Play className="w-4 h-4 text-[#18181B]" />
              Duration Range (Seconds)
            </label>
            <span className="bg-pink-900/60 text-[#18181B] font-bold px-3 py-1 rounded-full text-xs border border-pink-700/50">
              {minLen}s – {maxLen}s
            </span>
          </div>
          <div className="grid grid-cols-2 gap-4">
            <div>
              <span className="text-xs text-stone-500 block mb-1">Min Length</span>
              <input
                type="number"
                min={10}
                max={45}
                value={minLen}
                onChange={(e) => setMinLen(Number(e.target.value))}
                className="w-full bg-white border border-stone-200 rounded-lg px-3 py-1.5 text-[#18181B] text-sm focus:ring-1 focus:ring-pink-500"
              />
            </div>
            <div>
              <span className="text-xs text-stone-500 block mb-1">Max Length</span>
              <input
                type="number"
                min={30}
                max={120}
                value={maxLen}
                onChange={(e) => setMaxLen(Number(e.target.value))}
                className="w-full bg-white border border-stone-200 rounded-lg px-3 py-1.5 text-[#18181B] text-sm focus:ring-1 focus:ring-pink-500"
              />
            </div>
          </div>
        </div>
      </div>

      {/* Color Filter Swatches */}
      <div className="space-y-4">
        <h3 className="text-lg font-bold text-[#18181B]">Color Grade & Filter Preset</h3>
        <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-3">
          {COLOR_FILTERS.map((filter) => {
            const isSelected = colorFilter === filter.id;
            return (
              <button
                type="button"
                key={filter.id}
                onClick={() => setColorFilter(filter.id)}
                className={`p-3 rounded-xl border text-left transition-all ${
                  isSelected
                    ? 'border-purple-500 bg-zinc-900 ring-2 ring-purple-500/40'
                    : 'border-zinc-800 bg-zinc-900/40 hover:bg-zinc-900'
                }`}
              >
                <div className={`h-12 rounded-lg bg-gradient-to-br ${filter.gradient} mb-2 shadow-inner`}></div>
                <span className="text-xs font-semibold text-[#18181B] block">{filter.name}</span>
              </button>
            );
          })}
        </div>
      </div>

      {/* Caption Language & Accuracy Hint */}
      <div className="bg-[#FAF9F6] border border-stone-200 rounded-xl p-5 grid grid-cols-1 md:grid-cols-2 gap-4">
        <div className="space-y-1.5">
          <label className="text-sm font-semibold text-[#18181B] block">
            Speech &amp; Caption Language
          </label>
          <select
            value={captionLanguage}
            onChange={(e) => setCaptionLanguage(e.target.value)}
            className="w-full bg-white border border-stone-200 rounded-xl px-3 py-2.5 text-sm text-[#18181B] focus:outline-none focus:border-purple-500"
          >
            <option value="auto">Auto Detect (Smart Hinglish for Hindi)</option>
            <option value="hinglish">Hinglish (Hindi Speech → Roman Captions)</option>
            <option value="en">English Only</option>
            <option value="hi">Hindi (Original Script)</option>
          </select>
          <p className="text-[11px] text-stone-500">
            Powered by Whisper Large-v3-Turbo + AI Hinglish correction.
          </p>
        </div>

        <div className="space-y-1.5">
          <label className="text-sm font-semibold text-[#18181B] block">
            Names / Topic Hint (Optional)
          </label>
          <input
            type="text"
            value={captionPrompt}
            onChange={(e) => setCaptionPrompt(e.target.value)}
            placeholder="e.g. Aditya, podcast about AI, trading, startups"
            className="w-full bg-white border border-stone-200 rounded-xl px-3 py-2.5 text-sm text-[#18181B] focus:outline-none focus:border-purple-500"
          />
          <p className="text-[11px] text-stone-500">
            Helps spell speaker names, brand words, and Hinglish terms accurately.
          </p>
        </div>
      </div>

      {/* Auto-Reframe Toggle */}
      <div className="bg-[#FAF9F6] border border-stone-200 rounded-xl p-5 flex items-center justify-between">
        <div>
          <h4 className="font-semibold text-[#18181B] text-sm">Smart Auto-Reframing (Subject Centered)</h4>
          <p className="text-xs text-stone-500 mt-0.5">
            Uses MediaPipe face tracking at 5fps + moving average smoothing to keep the speaker centered in 9:16 vertical frame.
          </p>
        </div>
        <label className="relative inline-flex items-center cursor-pointer">
          <input
            type="checkbox"
            checked={autoReframe}
            onChange={(e) => setAutoReframe(e.target.checked)}
            className="sr-only peer"
          />
          <div className="w-11 h-6 bg-stone-300 peer-focus:outline-none rounded-full peer peer-checked:after:translate-x-full peer-checked:after:border-white after:content-[''] after:absolute after:top-[2px] after:left-[2px] after:bg-white after:border-zinc-300 after:border after:rounded-full after:h-5 after:w-5 after:transition-all peer-checked:bg-purple-600"></div>
        </label>
      </div>

      {/* Pre-Render Timeline Review Toggle */}
      <div className="bg-[#FAF9F6] border border-stone-200 rounded-xl p-5 flex items-center justify-between">
        <div>
          <h4 className="font-semibold text-[#18181B] text-sm">Review &amp; Edit on Timeline Before Rendering</h4>
          <p className="text-xs text-stone-500 mt-0.5">
            Pause after AI selects clips so you can trim length, cut middle sections, or fix captions before FFmpeg renders.
          </p>
        </div>
        <label className="relative inline-flex items-center cursor-pointer">
          <input
            type="checkbox"
            checked={reviewBeforeRender}
            onChange={(e) => setReviewBeforeRender(e.target.checked)}
            className="sr-only peer"
          />
          <div className="w-11 h-6 bg-stone-300 peer-focus:outline-none rounded-full peer peer-checked:after:translate-x-full peer-checked:after:border-white after:content-[''] after:absolute after:top-[2px] after:left-[2px] after:bg-white after:border-zinc-300 after:border after:rounded-full after:h-5 after:w-5 after:transition-all peer-checked:bg-amber-500"></div>
        </label>
      </div>

      {/* End-Card Promo Thumbnail (Last 5s Pop-up) */}
      <div className="bg-[#FAF9F6] border border-stone-200 rounded-xl p-5 space-y-3">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
          <div>
            <h4 className="font-semibold text-[#18181B] text-sm flex items-center gap-2">
              <ImageIcon className="w-4 h-4 text-[#18181B]" />
              Long Video Promo End-Card (Last {endCardDuration}s Pop-Up)
            </h4>
            <p className="text-xs text-stone-500 mt-0.5">
              Optional: Upload your long video&apos;s thumbnail to pop up with drop shadow &amp; blurred background in the last 5 seconds.
            </p>
          </div>
          {!endCardThumbUrl && (
            <label className="inline-flex items-center gap-2 cursor-pointer text-xs font-bold bg-stone-200 hover:bg-stone-300 text-[#18181B] border border-amber-500/40 px-4 py-2.5 rounded-xl shrink-0 transition-colors">
              {isUploadingThumb ? <Loader2 className="w-4 h-4 animate-spin" /> : <UploadCloud className="w-4 h-4" />}
              {isUploadingThumb ? 'Uploading...' : 'Upload Thumbnail'}
              <input
                type="file"
                accept=".jpg,.jpeg,.png,.webp"
                className="hidden"
                onChange={handleThumbUpload}
                disabled={isUploadingThumb}
              />
            </label>
          )}
        </div>

        {endCardThumbUrl && (
          <div className="flex flex-col sm:flex-row items-start sm:items-center gap-4 bg-[#FAF9F6] border border-stone-200 rounded-xl p-3">
            <img
              src={endCardThumbUrl}
              alt="Promo thumbnail"
              className="w-28 aspect-video rounded-lg object-cover border border-white/30 shadow-lg"
            />
            <div className="flex-1 space-y-2 w-full">
              <div className="flex items-center justify-between text-xs">
                <span className="text-emerald-400 font-semibold">Promo End-Card Enabled</span>
                <button
                  type="button"
                  onClick={() => {
                    setEndCardThumbPath(null);
                    setEndCardThumbUrl(null);
                  }}
                  className="text-rose-400 hover:text-rose-300 flex items-center gap-1 font-semibold"
                >
                  <X className="w-3.5 h-3.5" /> Remove
                </button>
              </div>
              <div className="flex items-center gap-3">
                <span className="text-[11px] text-stone-500 shrink-0">Duration: {endCardDuration}s</span>
                <input
                  type="range"
                  min={2}
                  max={10}
                  step={0.5}
                  value={endCardDuration}
                  onChange={(e) => setEndCardDuration(parseFloat(e.target.value))}
                  className="w-full accent-amber-500"
                />
              </div>
            </div>
          </div>
        )}
      </div>
          </div>
        )}
      </div>
    </form>
  );
}
