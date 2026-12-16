'use client';

import React, { useState } from 'react';
import {
  X,
  Volume2,
  Sparkles,
  Type,
  Palette,
  Sliders,
  Play,
  Layers,
  Music,
  Zap,
  CheckCircle2,
  Globe,
  Scissors,
  Image as ImageIcon,
  Upload,
} from 'lucide-react';
import { API_BASE_URL } from '@/lib/constants';
import { uploadThumbnail } from '@/lib/studioApi';
import {
  GeneratedScriptResponse,
  CustomSubtitleOptions,
  renderShortsVideo,
  RenderedShortResult,
} from '@/lib/shortsApi';

interface StoryReviewModalProps {
  scriptData: GeneratedScriptResponse;
  onClose: () => void;
  onRenderComplete: (results: RenderedShortResult[]) => void;
}

export function StoryReviewModal({ scriptData, onClose, onRenderComplete }: StoryReviewModalProps) {
  // Script and language states
  const [activeLang, setActiveLang] = useState<'en' | 'hi'>('en');

  // English fields
  const [hookEn, setHookEn] = useState(scriptData.scripts.hook_text_en || 'WAIT FOR IT');
  const [titleEn, setTitleEn] = useState(scriptData.scripts.title_en || 'Nobody Expected What Happened! 😱');
  const [scriptEn, setScriptEn] = useState(scriptData.scripts.script_en || '');
  const [voiceEn, setVoiceEn] = useState('en_us_guy');

  // Hindi fields
  const [hookHi, setHookHi] = useState(scriptData.scripts.hook_text_hi || 'ध्यान से देखो');
  const [titleHi, setTitleHi] = useState(scriptData.scripts.title_hi || 'इसके बाद जो हुआ यकीन नहीं होगा! 😱');
  const [scriptHi, setScriptHi] = useState(scriptData.scripts.script_hi || '');
  const [voiceHi, setVoiceHi] = useState('hi_in_madhur');

  // Customizer: Subtitles & Font
  const [fontFamily, setFontFamily] = useState('Arial Black');
  const [fontSize, setFontSize] = useState(72);
  const [primaryColor, setPrimaryColor] = useState('#FFE600'); // Yellow
  const [boxEnabled, setBoxEnabled] = useState(false);
  const [boxOpacity, setBoxOpacity] = useState(0.7);
  const [position, setPosition] = useState<'bottom' | 'center' | 'top'>('bottom');

  // Customizer: Video & Sound Transitions
  const [fadeTransition, setFadeTransition] = useState(true);
  const [sfxType, setSfxType] = useState<'whoosh' | 'pop' | 'hit' | 'none'>('whoosh');
  const [musicPreset, setMusicPreset] = useState('suspense');
  const [musicVolume, setMusicVolume] = useState(0.12);
  const [endCardThumbPath, setEndCardThumbPath] = useState<string | undefined>(undefined);
  const [endCardThumbUrl, setEndCardThumbUrl] = useState<string | null>(null);
  const [endCardDuration, setEndCardDuration] = useState<number>(5);
  const [uploadingThumb, setUploadingThumb] = useState(false);

  // Render execution state
  const [isRendering, setIsRendering] = useState(false);
  const [renderStatus, setRenderStatus] = useState<string | null>(null);
  const [renderError, setRenderError] = useState<string | null>(null);

  const subtitleOptions: CustomSubtitleOptions = {
    font_family: fontFamily,
    font_size: fontSize,
    primary_color: primaryColor,
    secondary_color: '#FFFFFF',
    outline_color: '#000000',
    outline_width: 5,
    box_enabled: boxEnabled,
    box_color: '#000000',
    box_opacity: boxOpacity,
    position,
    chunk_size: 3,
  };

  const handleThumbUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setUploadingThumb(true);
    try {
      const res = await uploadThumbnail(file);
      setEndCardThumbPath(res.thumbnail_path);
      setEndCardThumbUrl(`${API_BASE_URL}${res.thumbnail_url}`);
    } catch (err: unknown) {
      setRenderError(err instanceof Error ? err.message : 'Thumbnail upload failed');
    } finally {
      setUploadingThumb(false);
    }
  };

  const handleRender = async (mode: 'en' | 'hi' | 'both') => {
    setIsRendering(true);
    setRenderError(null);
    const completedResults: RenderedShortResult[] = [];

    try {
      if (mode === 'en' || mode === 'both') {
        setRenderStatus('Synthesizing US English Voiceover & Rendering 9:16 Reel with SFX...');
        const enRes = await renderShortsVideo({
          project_id: scriptData.project_id,
          source_video_path: scriptData.source_video_path,
          language: 'en',
          script_text: scriptEn,
          hook_text: hookEn,
          title: titleEn,
          niche: scriptData.niche,
          voice_key: voiceEn,
          sfx_type: sfxType,
          fade_transition: fadeTransition,
          music_preset: musicPreset,
          music_volume: musicVolume,
          color_filter: 'none',
          subtitle_style: subtitleOptions,
          end_card_thumbnail: endCardThumbPath,
          end_card_duration: endCardDuration,
        });
        completedResults.push(enRes);
      }

      if (mode === 'hi' || mode === 'both') {
        setRenderStatus('Synthesizing Hindi Voiceover & Rendering 9:16 Reel with SFX...');
        const hiRes = await renderShortsVideo({
          project_id: scriptData.project_id,
          source_video_path: scriptData.source_video_path,
          language: 'hi',
          script_text: scriptHi,
          hook_text: hookHi,
          title: titleHi,
          niche: scriptData.niche,
          voice_key: voiceHi,
          sfx_type: sfxType,
          fade_transition: fadeTransition,
          music_preset: musicPreset,
          music_volume: musicVolume,
          color_filter: 'none',
          subtitle_style: subtitleOptions,
          end_card_thumbnail: endCardThumbPath,
          end_card_duration: endCardDuration,
        });
        completedResults.push(hiRes);
      }

      setRenderStatus('Render complete!');
      onRenderComplete(completedResults);
    } catch (err: any) {
      setRenderError(err.message || 'Render failed.');
    } finally {
      setIsRendering(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 bg-black/85 backdrop-blur-md flex items-center justify-center p-4 overflow-y-auto">
      <div className="bg-zinc-950 border border-zinc-800 rounded-3xl w-full max-w-5xl max-h-[92vh] flex flex-col shadow-2xl overflow-hidden my-auto">
        {/* Header */}
        <div className="px-6 py-4 border-b border-zinc-800/80 flex items-center justify-between bg-zinc-900/50">
          <div className="flex items-center gap-3">
            <div className="w-9 h-9 rounded-xl bg-gradient-to-tr from-amber-500 to-rose-500 flex items-center justify-center">
              <Sparkles className="w-5 h-5 text-white" />
            </div>
            <div>
              <h3 className="text-base font-bold text-white">Review Storyline & Customize Editing</h3>
              <p className="text-xs text-zinc-400">
                Accurate visual context extracted. Tweak scripts, fonts, colors, and SFX before rendering.
              </p>
            </div>
          </div>
          <button
            onClick={onClose}
            disabled={isRendering}
            className="w-8 h-8 rounded-lg bg-zinc-800 hover:bg-zinc-700 text-zinc-400 hover:text-white flex items-center justify-center transition-colors"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        {/* Modal Body */}
        <div className="p-6 overflow-y-auto space-y-6 flex-1 text-zinc-200">
          {/* Visual Analysis Badge */}
          <div className="p-4 bg-amber-500/10 border border-amber-500/20 rounded-2xl">
            <div className="flex items-center gap-2 mb-1 text-amber-400 text-xs font-bold uppercase tracking-wider">
              <CheckCircle2 className="w-4 h-4" />
              <span>Accurate Visual Summary (AI Keyframe Vision)</span>
            </div>
            <p className="text-xs text-zinc-300 leading-relaxed">{scriptData.visual_summary}</p>
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
            {/* Left Column (7 cols): Story Script & Dual Language */}
            <div className="lg:col-span-7 space-y-4">
              {/* Language Switcher Tabs */}
              <div className="flex items-center gap-2 p-1 bg-zinc-900 rounded-xl border border-zinc-800">
                <button
                  type="button"
                  onClick={() => setActiveLang('en')}
                  className={`flex-1 flex items-center justify-center gap-2 py-2 rounded-lg text-xs font-bold transition-colors ${
                    activeLang === 'en'
                      ? 'bg-gradient-to-r from-amber-500 to-rose-500 text-white'
                      : 'text-zinc-400 hover:text-white'
                  }`}
                >
                  <Globe className="w-3.5 h-3.5" />
                  <span>🇺🇸 US English Reel</span>
                </button>
                <button
                  type="button"
                  onClick={() => setActiveLang('hi')}
                  className={`flex-1 flex items-center justify-center gap-2 py-2 rounded-lg text-xs font-bold transition-colors ${
                    activeLang === 'hi'
                      ? 'bg-gradient-to-r from-amber-500 to-rose-500 text-white'
                      : 'text-zinc-400 hover:text-white'
                  }`}
                >
                  <Globe className="w-3.5 h-3.5" />
                  <span>🇮🇳 Hindi Reel (Facto Style)</span>
                </button>
              </div>

              {/* Active Language Editor */}
              {activeLang === 'en' ? (
                <div className="space-y-4 bg-zinc-900/60 p-4 rounded-2xl border border-zinc-800/80">
                  <div>
                    <label className="block text-[11px] font-bold text-zinc-400 uppercase tracking-wider mb-1">
                      Opening Hook Overlay (2-4 Words ALL-CAPS)
                    </label>
                    <input
                      type="text"
                      value={hookEn}
                      onChange={(e) => setHookEn(e.target.value)}
                      placeholder="WAIT FOR IT 😱"
                      className="w-full bg-zinc-950 border border-zinc-800 rounded-xl px-3.5 py-2 text-sm font-bold text-amber-400 focus:outline-none focus:border-amber-500"
                    />
                  </div>

                  <div>
                    <label className="block text-[11px] font-bold text-zinc-400 uppercase tracking-wider mb-1">
                      US Story Narration Script (Editable)
                    </label>
                    <textarea
                      rows={5}
                      value={scriptEn}
                      onChange={(e) => setScriptEn(e.target.value)}
                      className="w-full bg-zinc-950 border border-zinc-800 rounded-xl p-3 text-xs leading-relaxed text-zinc-200 focus:outline-none focus:border-amber-500 resize-none font-sans"
                    />
                  </div>

                  <div>
                    <label className="block text-[11px] font-bold text-zinc-400 uppercase tracking-wider mb-1">
                      YouTube / Reel Title
                    </label>
                    <input
                      type="text"
                      value={titleEn}
                      onChange={(e) => setTitleEn(e.target.value)}
                      className="w-full bg-zinc-950 border border-zinc-800 rounded-xl px-3.5 py-2 text-xs text-white focus:outline-none focus:border-amber-500"
                    />
                  </div>

                  <div>
                    <label className="block text-[11px] font-bold text-zinc-400 uppercase tracking-wider mb-1">
                      American AI Voice Persona
                    </label>
                    <select
                      value={voiceEn}
                      onChange={(e) => setVoiceEn(e.target.value)}
                      className="w-full bg-zinc-950 border border-zinc-800 rounded-xl px-3 py-2 text-xs text-zinc-300 focus:outline-none focus:border-amber-500"
                    >
                      <option value="en_us_guy">⚡ Guy — US Viral Energy (Fast & Punchy)</option>
                      <option value="en_us_christopher">🎙️ Christopher — US Documentary Deep</option>
                      <option value="en_us_steffan">🎭 Steffan — US Dramatic Storyteller</option>
                      <option value="en_us_tony">💼 Tony — US Confident Authority</option>
                      <option value="en_us_jenny">🌟 Jenny — US Natural Female</option>
                      <option value="en_us_aria">🎶 Aria — US Expressive Dynamic Female</option>
                      <option value="en_us_davis">😎 Davis — US Casual & Cool</option>
                      <option value="en_gb_ryan">🇬🇧 Ryan — British Documentary Narrator</option>
                    </select>
                  </div>
                </div>
              ) : (
                <div className="space-y-4 bg-zinc-900/60 p-4 rounded-2xl border border-zinc-800/80">
                  <div>
                    <label className="block text-[11px] font-bold text-zinc-400 uppercase tracking-wider mb-1">
                      Opening Hook Overlay (Hindi / Hinglish)
                    </label>
                    <input
                      type="text"
                      value={hookHi}
                      onChange={(e) => setHookHi(e.target.value)}
                      placeholder="ध्यान से देखो 😱"
                      className="w-full bg-zinc-950 border border-zinc-800 rounded-xl px-3.5 py-2 text-sm font-bold text-amber-400 focus:outline-none focus:border-amber-500"
                    />
                  </div>

                  <div>
                    <label className="block text-[11px] font-bold text-zinc-400 uppercase tracking-wider mb-1">
                      Hindi Story Narration Script (Editable)
                    </label>
                    <textarea
                      rows={5}
                      value={scriptHi}
                      onChange={(e) => setScriptHi(e.target.value)}
                      className="w-full bg-zinc-950 border border-zinc-800 rounded-xl p-3 text-xs leading-relaxed text-zinc-200 focus:outline-none focus:border-amber-500 resize-none"
                    />
                  </div>

                  <div>
                    <label className="block text-[11px] font-bold text-zinc-400 uppercase tracking-wider mb-1">
                      YouTube / Reel Title
                    </label>
                    <input
                      type="text"
                      value={titleHi}
                      onChange={(e) => setTitleHi(e.target.value)}
                      className="w-full bg-zinc-950 border border-zinc-800 rounded-xl px-3.5 py-2 text-xs text-white focus:outline-none focus:border-amber-500"
                    />
                  </div>

                  <div>
                    <label className="block text-[11px] font-bold text-zinc-400 uppercase tracking-wider mb-1">
                      Hindi AI Voice Persona
                    </label>
                    <select
                      value={voiceHi}
                      onChange={(e) => setVoiceHi(e.target.value)}
                      className="w-full bg-zinc-950 border border-zinc-800 rounded-xl px-3 py-2 text-xs text-zinc-300 focus:outline-none focus:border-amber-500"
                    >
                      <option value="hi_in_madhur">⚡ Madhur — Hindi Viral Fact Narrator (Facto Style)</option>
                      <option value="hi_in_swara">🎭 Swara — Hindi Expressive Female Storyteller</option>
                    </select>
                  </div>
                </div>
              )}
            </div>

            {/* Right Column (5 cols): Editing Customization & Sound Effects */}
            <div className="lg:col-span-5 space-y-4">
              <div className="bg-zinc-900/60 p-4 rounded-2xl border border-zinc-800/80 space-y-4">
                <div className="flex items-center gap-2 text-xs font-bold text-zinc-200 border-b border-zinc-800 pb-2">
                  <Palette className="w-4 h-4 text-amber-400" />
                  <span>Subtitle & Font Customizer</span>
                </div>

                {/* Font Selector */}
                <div>
                  <label className="block text-[11px] font-medium text-zinc-400 mb-1">Font Family</label>
                  <select
                    value={fontFamily}
                    onChange={(e) => setFontFamily(e.target.value)}
                    className="w-full bg-zinc-950 border border-zinc-800 rounded-xl px-3 py-1.5 text-xs text-white focus:outline-none focus:border-amber-500"
                  >
                    <option value="Arial Black">Arial Black (Bold Viral Standard)</option>
                    <option value="Impact">Impact (Classic Meme Punch)</option>
                    <option value="Montserrat">Montserrat (Modern Clean)</option>
                    <option value="Helvetica">Helvetica (Minimal Elegant)</option>
                  </select>
                </div>

                {/* Color Swatches */}
                <div>
                  <label className="block text-[11px] font-medium text-zinc-400 mb-1.5">
                    Highlight Active Word Color
                  </label>
                  <div className="flex items-center gap-2">
                    {[
                      { hex: '#FFE600', name: 'Yellow' },
                      { hex: '#00FF66', name: 'Toxic Green' },
                      { hex: '#00F0FF', name: 'Cyan' },
                      { hex: '#FFFFFF', name: 'White' },
                    ].map((col) => (
                      <button
                        key={col.hex}
                        type="button"
                        onClick={() => setPrimaryColor(col.hex)}
                        className={`flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg border text-xs transition-all ${
                          primaryColor === col.hex
                            ? 'border-white bg-zinc-800 text-white'
                            : 'border-zinc-800 bg-zinc-950 text-zinc-400'
                        }`}
                      >
                        <span className="w-3 h-3 rounded-full" style={{ backgroundColor: col.hex }} />
                        <span>{col.name}</span>
                      </button>
                    ))}
                  </div>
                </div>

                {/* Background Box & Opacity */}
                <div className="pt-2 border-t border-zinc-800/80 space-y-2">
                  <div className="flex items-center justify-between">
                    <span className="text-xs font-medium text-zinc-300">Subtitle Container Box</span>
                    <button
                      type="button"
                      onClick={() => setBoxEnabled(!boxEnabled)}
                      className={`px-2.5 py-1 rounded-md text-[11px] font-bold ${
                        boxEnabled ? 'bg-amber-500 text-black' : 'bg-zinc-800 text-zinc-400'
                      }`}
                    >
                      {boxEnabled ? 'ON' : 'OFF'}
                    </button>
                  </div>

                  {boxEnabled && (
                    <div>
                      <div className="flex justify-between text-[11px] text-zinc-400 mb-1">
                        <span>Box Opacity</span>
                        <span>{Math.round(boxOpacity * 100)}%</span>
                      </div>
                      <input
                        type="range"
                        min={0.2}
                        max={1.0}
                        step={0.05}
                        value={boxOpacity}
                        onChange={(e) => setBoxOpacity(Number(e.target.value))}
                        className="w-full h-1 bg-zinc-800 rounded-lg appearance-none cursor-pointer accent-amber-500"
                      />
                    </div>
                  )}
                </div>

                {/* Transitions & SFX Section */}
                <div className="pt-2 border-t border-zinc-800/80 space-y-3">
                  <div className="flex items-center gap-2 text-xs font-bold text-zinc-200">
                    <Scissors className="w-4 h-4 text-rose-400" />
                    <span>Opening Transition & Sound Effects</span>
                  </div>

                  {/* Fade Transition */}
                  <div className="flex items-center justify-between">
                    <span className="text-xs text-zinc-300">Fade In / Fade Out</span>
                    <button
                      type="button"
                      onClick={() => setFadeTransition(!fadeTransition)}
                      className={`px-2.5 py-1 rounded-md text-[11px] font-bold ${
                        fadeTransition ? 'bg-emerald-500 text-black' : 'bg-zinc-800 text-zinc-400'
                      }`}
                    >
                      {fadeTransition ? 'ENABLED' : 'DISABLED'}
                    </button>
                  </div>

                  {/* Sound Effect Type */}
                  <div>
                    <label className="block text-[11px] font-medium text-zinc-400 mb-1">
                      Opening Hook Sound Effect
                    </label>
                    <div className="grid grid-cols-4 gap-1.5">
                      {[
                        { id: 'whoosh', label: '💨 Whoosh' },
                        { id: 'pop', label: '🎈 Pop' },
                        { id: 'hit', label: '💥 Hit' },
                        { id: 'none', label: 'None' },
                      ].map((item) => (
                        <button
                          key={item.id}
                          type="button"
                          onClick={() => setSfxType(item.id as any)}
                          className={`py-1.5 px-2 rounded-lg text-[11px] font-semibold border transition-all ${
                            sfxType === item.id
                              ? 'bg-amber-500/20 border-amber-500 text-amber-300'
                              : 'bg-zinc-950 border-zinc-800 text-zinc-400'
                          }`}
                        >
                          {item.label}
                        </button>
                      ))}
                    </div>
                  </div>

                  {/* Background Music Preset */}
                  <div>
                    <label className="block text-[11px] font-medium text-zinc-400 mb-1">
                      Background Music (Auto-Ducked)
                    </label>
                    <select
                      value={musicPreset}
                      onChange={(e) => setMusicPreset(e.target.value)}
                      className="w-full bg-zinc-950 border border-zinc-800 rounded-xl px-3 py-1.5 text-xs text-white focus:outline-none focus:border-amber-500"
                    >
                      <option value="suspense">Suspense & Mystery (Facto Madhu style)</option>
                      <option value="dark_mystery">Dark Mystery & True Crime</option>
                      <option value="upbeat">Upbeat & Energetic Hype</option>
                      <option value="cinematic">Epic Cinematic Orchestral</option>
                      <option value="none">No Background Music</option>
                    </select>
                  </div>

                  {/* End-Card Promo Thumbnail */}
                  <div className="pt-2 border-t border-zinc-800/80 space-y-2">
                    <div className="flex items-center justify-between">
                      <span className="text-xs font-bold text-zinc-200 flex items-center gap-1.5">
                        <ImageIcon className="w-3.5 h-3.5 text-amber-400" />
                        Promo Thumbnail (Last {endCardDuration}s)
                      </span>
                      {endCardThumbUrl && (
                        <button
                          type="button"
                          onClick={() => {
                            setEndCardThumbPath(undefined);
                            setEndCardThumbUrl(null);
                          }}
                          className="text-[11px] text-rose-400 hover:text-rose-300 font-semibold"
                        >
                          Remove
                        </button>
                      )}
                    </div>
                    {endCardThumbUrl ? (
                      <div className="flex items-center gap-2.5 bg-zinc-950 border border-zinc-800 rounded-xl p-2">
                        <img src={endCardThumbUrl} alt="Promo" className="w-16 aspect-video rounded object-cover" />
                        <div className="flex-1 space-y-1">
                          <span className="text-[10px] text-emerald-400 font-semibold block">Pop-up + blur active ({endCardDuration}s)</span>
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
                    ) : (
                      <label className="flex items-center justify-center gap-1.5 cursor-pointer text-[11px] text-zinc-300 hover:text-white border border-dashed border-zinc-700 hover:border-amber-500 rounded-xl py-2 transition-colors">
                        <Upload className="w-3.5 h-3.5 text-amber-400" />
                        {uploadingThumb ? 'Uploading...' : 'Upload Long Video Thumbnail'}
                        <input
                          type="file"
                          accept=".jpg,.jpeg,.png,.webp"
                          className="hidden"
                          onChange={handleThumbUpload}
                          disabled={uploadingThumb}
                        />
                      </label>
                    )}
                  </div>
                </div>
              </div>
            </div>
          </div>

          {/* Feedback & Errors */}
          {renderError && (
            <div className="p-3.5 bg-rose-500/10 border border-rose-500/30 rounded-xl text-xs text-rose-400">
              {renderError}
            </div>
          )}

          {renderStatus && (
            <div className="p-3 bg-amber-500/10 border border-amber-500/30 rounded-xl text-xs text-amber-300 flex items-center gap-2">
              <div className="w-3.5 h-3.5 border-2 border-amber-400/30 border-t-amber-400 rounded-full animate-spin" />
              <span>{renderStatus}</span>
            </div>
          )}
        </div>

        {/* Footer Actions */}
        <div className="px-6 py-4 border-t border-zinc-800 bg-zinc-900/60 flex flex-col sm:flex-row items-center justify-between gap-3">
          <button
            onClick={onClose}
            disabled={isRendering}
            className="w-full sm:w-auto px-4 py-2.5 rounded-xl text-xs font-semibold text-zinc-400 hover:text-white transition-colors"
          >
            Cancel
          </button>

          <div className="flex items-center gap-2.5 w-full sm:w-auto">
            <button
              onClick={() => handleRender('en')}
              disabled={isRendering}
              className="flex-1 sm:flex-none px-4 py-2.5 rounded-xl bg-zinc-800 hover:bg-zinc-700 text-white text-xs font-bold transition-all disabled:opacity-50"
            >
              Render US English Only
            </button>
            <button
              onClick={() => handleRender('hi')}
              disabled={isRendering}
              className="flex-1 sm:flex-none px-4 py-2.5 rounded-xl bg-zinc-800 hover:bg-zinc-700 text-white text-xs font-bold transition-all disabled:opacity-50"
            >
              Render Hindi Only
            </button>
            <button
              onClick={() => handleRender('both')}
              disabled={isRendering}
              className="flex-1 sm:flex-none px-5 py-2.5 rounded-xl bg-gradient-to-r from-amber-500 via-rose-500 to-violet-600 text-white text-xs font-bold shadow-lg shadow-rose-500/25 hover:opacity-95 transition-all flex items-center justify-center gap-2 disabled:opacity-50"
            >
              <Zap className="w-3.5 h-3.5" />
              <span>Render Both (US + Hindi Pack)</span>
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
