'use client';

import React from 'react';
import { SUBTITLE_STYLES, COLOR_FILTERS, VIDEO_QUALITIES, PLAYBACK_SPEEDS, PlaybackSpeed, JobParams, API_BASE_URL } from '@/lib/constants';
import { inspectSourceQuality } from '@/lib/api';
import { Sparkles, Sliders, Play, Video, Wand2, ShieldAlert, Cpu, UploadCloud, FileVideo, CheckCircle2, Loader2, Gauge } from 'lucide-react';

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
  const [subtitleStyle, setSubtitleStyle] = React.useState('bold_karaoke_yellow');
  const [colorFilter, setColorFilter] = React.useState('none');
  const [autoReframe, setAutoReframe] = React.useState(true);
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
      language: 'auto',
    };

    setVideoQuality(finalQuality);
    setQualityCheck(null);
    onSubmit(params);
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

  return (
    <form onSubmit={handleSubmit} className="space-y-8 max-w-4xl mx-auto">
      {/* URL / File Input Box */}
      <div className="relative group">
        <div className="absolute -inset-1 bg-gradient-to-r from-purple-600 via-pink-600 to-amber-500 rounded-2xl blur-md opacity-40 group-hover:opacity-75 transition duration-500"></div>
        <div className="relative bg-zinc-900 border border-zinc-800 rounded-2xl p-4 sm:p-6 shadow-2xl space-y-4">
          <div className="flex items-center justify-between">
            <label className="block text-sm font-semibold text-zinc-300 uppercase tracking-wider">
              Source Video (YouTube URL or Local File)
            </label>
            <div>
              <input
                type="file"
                ref={fileInputRef}
                onChange={handleFileUpload}
                accept="video/mp4,video/x-m4v,video/mkv,video/quicktime,video/webm"
                className="hidden"
              />
              <button
                type="button"
                onClick={() => fileInputRef.current?.click()}
                disabled={isUploading}
                className="flex items-center gap-1.5 text-xs font-semibold text-purple-300 hover:text-purple-200 bg-purple-950/60 hover:bg-purple-900/80 border border-purple-800/60 px-3 py-1.5 rounded-lg transition"
              >
                {isUploading ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <UploadCloud className="w-3.5 h-3.5" />}
                {isUploading ? 'Uploading Video...' : 'Upload Video File'}
              </button>
            </div>
          </div>

          <div className="flex flex-col sm:flex-row gap-3">
            <div className="relative flex-1">
              <Video className="absolute left-4 top-1/2 -translate-y-1/2 text-zinc-500 w-5 h-5" />
              <input
                type="text"
                required
                placeholder="Paste YouTube link (https://...) or upload video file"
                value={url}
                onChange={(e) => {
                  setUrl(e.target.value);
                  setUploadedFileName(null);
                }}
                className="w-full bg-zinc-950 border border-zinc-800 rounded-xl pl-12 pr-4 py-3.5 text-zinc-100 placeholder-zinc-500 focus:outline-none focus:ring-2 focus:ring-purple-500 transition"
              />
            </div>
            <button
              type="submit"
              disabled={isLoading || isUploading || !url.trim() || isCheckingQuality}
              className="bg-gradient-to-r from-purple-600 to-pink-600 hover:from-purple-500 hover:to-pink-500 text-white font-bold px-8 py-3.5 rounded-xl shadow-lg hover:shadow-purple-500/25 transition duration-200 disabled:opacity-50 flex items-center justify-center gap-2 whitespace-nowrap"
            >
              {isLoading || isCheckingQuality ? (
                <div className="w-5 h-5 border-2 border-white border-t-transparent rounded-full animate-spin"></div>
              ) : (
                <>
                  <Wand2 className="w-5 h-5" />
                  Generate Clips
                </>
              )}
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
      </div>

      {/* Quality Warning Callout */}
      <div className="bg-purple-950/30 border border-purple-800/40 rounded-xl p-4 flex items-start gap-3 text-purple-200 text-sm">
        <ShieldAlert className="w-5 h-5 text-purple-400 shrink-0 mt-0.5" />
        <div>
          <span className="font-semibold text-purple-300">Quality Over Quantity Principle:</span> The clip count below acts as a <span className="underline decoration-purple-400">ceiling limit</span>, not a forced target. The AI will only output clips that score 6/10 or higher for viral potential and standalone context.
        </div>
      </div>

      {/* AI Model Provider Selection */}
      <div className="space-y-3">
        <div className="flex items-center justify-between">
          <label className="text-sm font-bold text-zinc-200 flex items-center gap-2">
            <Cpu className="w-4 h-4 text-purple-400" />
            AI Hook & Clip Selection Engine
          </label>
          <span className="text-xs text-zinc-500 font-mono">Multi-Provider with Auto-Fallback</span>
        </div>
        <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
          <button
            type="button"
            onClick={() => setAiProvider('groq')}
            className={`p-4 rounded-xl border text-left transition-all relative ${
              aiProvider === 'groq'
                ? 'border-purple-500 bg-purple-950/20 ring-2 ring-purple-500/40 shadow-lg shadow-purple-500/10'
                : 'border-zinc-800 bg-zinc-900/50 hover:bg-zinc-900 hover:border-zinc-700'
            }`}
          >
            <div className="flex items-center justify-between mb-1.5">
              <span className="font-bold text-sm text-zinc-100 flex items-center gap-1.5">
                ⚡ Groq Engine
              </span>
              <span className="text-[10px] bg-purple-500/20 text-purple-300 border border-purple-500/40 px-1.5 py-0.5 rounded font-mono">
                Ultra-Fast
              </span>
            </div>
            <p className="text-xs text-zinc-400 leading-relaxed">
              Qwen 27B / Llama 70B for instant analysis & ultra-low latency selection.
            </p>
          </button>

          <button
            type="button"
            onClick={() => setAiProvider('gemini')}
            className={`p-4 rounded-xl border text-left transition-all relative ${
              aiProvider === 'gemini'
                ? 'border-pink-500 bg-pink-950/20 ring-2 ring-pink-500/40 shadow-lg shadow-pink-500/10'
                : 'border-zinc-800 bg-zinc-900/50 hover:bg-zinc-900 hover:border-zinc-700'
            }`}
          >
            <div className="flex items-center justify-between mb-1.5">
              <span className="font-bold text-sm text-zinc-100 flex items-center gap-1.5">
                ✨ Google Gemini
              </span>
              <span className="text-[10px] bg-pink-500/20 text-pink-300 border border-pink-500/40 px-1.5 py-0.5 rounded font-mono">
                High Virality
              </span>
            </div>
            <p className="text-xs text-zinc-400 leading-relaxed">
              Gemini 2.5 Flash for deep storytelling extraction & punchy viral titles.
            </p>
          </button>

          <button
            type="button"
            onClick={() => setAiProvider('auto')}
            className={`p-4 rounded-xl border text-left transition-all relative ${
              aiProvider === 'auto'
                ? 'border-amber-500 bg-amber-950/20 ring-2 ring-amber-500/40 shadow-lg shadow-amber-500/10'
                : 'border-zinc-800 bg-zinc-900/50 hover:bg-zinc-900 hover:border-zinc-700'
            }`}
          >
            <div className="flex items-center justify-between mb-1.5">
              <span className="font-bold text-sm text-zinc-100 flex items-center gap-1.5">
                🤖 Auto-Select
              </span>
              <span className="text-[10px] bg-amber-500/20 text-amber-300 border border-amber-500/40 px-1.5 py-0.5 rounded font-mono">
                Smart Router
              </span>
            </div>
            <p className="text-xs text-zinc-400 leading-relaxed">
              Dynamically routes to available keys with seamless cross-fallback.
            </p>
          </button>
        </div>
      </div>

      {/* Video Quality & Download Resolution */}
      <div className="space-y-3">
        <div className="flex items-center justify-between">
          <label className="text-sm font-bold text-zinc-200 flex items-center gap-2">
            <Gauge className="w-4 h-4 text-pink-400" />
            Video Download Quality & Resolution
          </label>
          <span className="text-xs text-zinc-500 font-mono">100% Free • yt-dlp & FFmpeg UHD</span>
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
                    ? 'border-purple-500 bg-purple-950/20 ring-2 ring-purple-500/40 shadow-lg shadow-purple-500/10'
                    : 'border-zinc-800 bg-zinc-900/50 hover:bg-zinc-900 hover:border-zinc-700'
                }`}
              >
                <div className="flex items-center justify-between mb-1.5">
                  <span className="font-bold text-sm text-zinc-100 flex items-center gap-1.5">
                    {q.emoji} {q.name}
                  </span>
                  <span
                    className={`text-[10px] px-1.5 py-0.5 rounded font-mono ${
                      q.id === '4k'
                        ? 'bg-pink-500/20 text-pink-300 border border-pink-500/40'
                        : q.id === '1080p'
                        ? 'bg-purple-500/20 text-purple-300 border border-purple-500/40'
                        : 'bg-zinc-800 text-zinc-400 border border-zinc-700'
                    }`}
                  >
                    {q.badge}
                  </span>
                </div>
                <p className="text-xs text-zinc-400 leading-relaxed">{q.desc}</p>
              </button>
            );
          })}
        </div>
      </div>

      {/* Sliders Grid */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-6 bg-zinc-900 border border-zinc-800/80 rounded-2xl p-6 shadow-xl">
        {/* Clip Count Slider */}
        <div className="space-y-3">
          <div className="flex justify-between items-center">
            <label className="text-sm font-medium text-zinc-300 flex items-center gap-2">
              <Sliders className="w-4 h-4 text-purple-400" />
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
                className="w-16 bg-zinc-950 border border-purple-700/60 rounded-lg px-2 py-0.5 text-center text-sm font-bold text-purple-300 focus:outline-none focus:ring-1 focus:ring-purple-500"
              />
              <span className="text-xs text-zinc-400 font-medium">clips</span>
            </div>
          </div>
          <input
            type="range"
            min={1}
            max={80}
            value={clipCount}
            onChange={(e) => setClipCount(Number(e.target.value))}
            className="w-full accent-purple-500 bg-zinc-800 rounded-lg cursor-pointer h-2"
          />
          {/* Quick preset buttons */}
          <div className="flex items-center justify-between gap-1 pt-1">
            <span className="text-[11px] text-zinc-500">Quick Picks:</span>
            <div className="flex items-center gap-1.5">
              {[5, 10, 20, 40, 60, 80].map((num) => (
                <button
                  key={num}
                  type="button"
                  onClick={() => setClipCount(num)}
                  className={`text-[11px] px-2 py-0.5 rounded-md border transition-all ${
                    clipCount === num
                      ? 'bg-purple-600 text-white border-purple-500 font-bold'
                      : 'bg-zinc-800/80 text-zinc-400 border-zinc-700/60 hover:text-zinc-200 hover:bg-zinc-700'
                  }`}
                >
                  {num}
                </button>
              ))}
            </div>
          </div>
          <p className="text-xs text-zinc-500">Generate anywhere from 1 to 80 viral clips in one go</p>
        </div>

        {/* Initial Render Speed */}
        <div className="space-y-3">
          <div className="flex justify-between items-center">
            <label className="text-sm font-medium text-zinc-300 flex items-center gap-2">
              <Gauge className="w-4 h-4 text-amber-400" />
              Render Speed
            </label>
            <span className="bg-amber-900/60 text-amber-300 font-bold px-3 py-1 rounded-full text-xs border border-amber-700/50">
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
                    ? 'border-amber-500 bg-amber-500/20 text-amber-300 ring-1 ring-amber-500/50'
                    : 'border-zinc-700 hover:border-zinc-600 bg-zinc-800/50 text-zinc-400 hover:text-zinc-200'
                }`}
              >
                {speed}x
              </button>
            ))}
          </div>
          <p className="text-xs text-zinc-500">Applies to the first render for every generated clip</p>
        </div>

        {/* Clip Duration Range */}
        <div className="space-y-3">
          <div className="flex justify-between items-center">
            <label className="text-sm font-medium text-zinc-300 flex items-center gap-2">
              <Play className="w-4 h-4 text-pink-400" />
              Duration Range (Seconds)
            </label>
            <span className="bg-pink-900/60 text-pink-300 font-bold px-3 py-1 rounded-full text-xs border border-pink-700/50">
              {minLen}s – {maxLen}s
            </span>
          </div>
          <div className="grid grid-cols-2 gap-4">
            <div>
              <span className="text-xs text-zinc-400 block mb-1">Min Length</span>
              <input
                type="number"
                min={10}
                max={45}
                value={minLen}
                onChange={(e) => setMinLen(Number(e.target.value))}
                className="w-full bg-zinc-950 border border-zinc-800 rounded-lg px-3 py-1.5 text-zinc-200 text-sm focus:ring-1 focus:ring-pink-500"
              />
            </div>
            <div>
              <span className="text-xs text-zinc-400 block mb-1">Max Length</span>
              <input
                type="number"
                min={30}
                max={120}
                value={maxLen}
                onChange={(e) => setMaxLen(Number(e.target.value))}
                className="w-full bg-zinc-950 border border-zinc-800 rounded-lg px-3 py-1.5 text-zinc-200 text-sm focus:ring-1 focus:ring-pink-500"
              />
            </div>
          </div>
        </div>
      </div>

      {/* Subtitle Style Cards */}
      <div className="space-y-4">
        <h3 className="text-lg font-bold text-zinc-100 flex items-center gap-2">
          <Sparkles className="w-5 h-5 text-amber-400" />
          Select Subtitle Style
        </h3>
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
          {SUBTITLE_STYLES.map((style) => {
            const isSelected = subtitleStyle === style.id;
            return (
              <div
                key={style.id}
                onClick={() => setSubtitleStyle(style.id)}
                className={`cursor-pointer rounded-2xl p-5 border transition-all duration-300 relative overflow-hidden ${
                  isSelected
                    ? 'bg-zinc-900 border-purple-500 shadow-xl shadow-purple-500/10 ring-2 ring-purple-500/50'
                    : 'bg-zinc-900/50 border-zinc-800/80 hover:border-zinc-700 hover:bg-zinc-900'
                }`}
              >
                {/* Mock Visual Subtitle Box */}
                <div className="h-24 rounded-xl bg-zinc-950 border border-zinc-800/60 flex items-center justify-center p-3 mb-4 text-center">
                  <span
                    className="font-extrabold uppercase text-lg tracking-wide"
                    style={{ color: style.highlightColor }}
                  >
                    {style.sampleText}
                  </span>
                </div>
                <h4 className="font-semibold text-zinc-200 text-sm">{style.name}</h4>
                <p className="text-xs text-zinc-400 mt-1">{style.desc}</p>
              </div>
            );
          })}
        </div>
      </div>

      {/* Color Filter Swatches */}
      <div className="space-y-4">
        <h3 className="text-lg font-bold text-zinc-100">Color Grade & Filter Preset</h3>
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
                <span className="text-xs font-semibold text-zinc-300 block">{filter.name}</span>
              </button>
            );
          })}
        </div>
      </div>

      {/* Auto-Reframe Toggle */}
      <div className="bg-zinc-900 border border-zinc-800/80 rounded-xl p-5 flex items-center justify-between">
        <div>
          <h4 className="font-semibold text-zinc-200 text-sm">Smart Auto-Reframing (Subject Centered)</h4>
          <p className="text-xs text-zinc-400 mt-0.5">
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
          <div className="w-11 h-6 bg-zinc-800 peer-focus:outline-none rounded-full peer peer-checked:after:translate-x-full peer-checked:after:border-white after:content-[''] after:absolute after:top-[2px] after:left-[2px] after:bg-white after:border-zinc-300 after:border after:rounded-full after:h-5 after:w-5 after:transition-all peer-checked:bg-purple-600"></div>
        </label>
      </div>
    </form>
  );
}
