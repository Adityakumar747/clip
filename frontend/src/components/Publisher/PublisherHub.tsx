'use client';

import React, { useState, useEffect, useRef } from 'react';
import {
  Send,
  Calendar,
  Plus,
  Clock,
  CheckCircle2,
  AlertCircle,
  Play,
  Layers,
  Sparkles,
  RefreshCw,
  ExternalLink,
  ShieldCheck,
  Trash2,
  Upload,
  FileVideo,
  Archive,
  X,
  ChevronDown,
  Globe,
  Tv,
  Key,
  HelpCircle,
  Sliders,
  Check,
  Zap,
  FolderUp,
  Scissors,
} from 'lucide-react';
import VideoTimelineEditorModal from '@/components/VideoTimelineEditorModal';
import { VideoEditRenderResult } from '@/lib/studioApi';

function YoutubeIcon({ className }: { className?: string }) {
  return (
    <svg className={className} viewBox="0 0 24 24" fill="currentColor">
      <path d="M23.498 6.186a3.016 3.016 0 0 0-2.122-2.136C19.505 3.545 12 3.545 12 3.545s-7.505 0-9.377.505A3.017 3.017 0 0 0 .502 6.186C0 8.07 0 12 0 12s0 3.93.502 5.814a3.016 3.016 0 0 0 2.122 2.136c1.871.505 9.376.505 9.376.505s7.505 0 9.377-.505a3.015 3.015 0 0 0 2.122-2.136C24 15.93 24 12 24 12s0-3.93-.502-5.814zM9.545 15.568V8.432L15.818 12l-6.273 3.568z"/>
    </svg>
  );
}

function InstagramIcon({ className }: { className?: string }) {
  return (
    <svg className={className} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
      <rect x="2" y="2" width="20" height="20" rx="5" ry="5"/>
      <path d="M16 11.37A4 4 0 1 1 12.63 8 4 4 0 0 1 16 11.37z"/>
      <line x1="17.5" y1="6.5" x2="17.51" y2="6.5"/>
    </svg>
  );
}

import {
  ChannelItem,
  QueueItem,
  RenderedVideo,
  SchedulerStatus,
  fetchChannels,
  createChannel,
  updateChannel,
  deleteChannel,
  fetchPublishQueue,
  fetchSchedulerStatus,
  scheduleBulkUpload,
  runSingleQueueUpload,
  deleteQueueItem,
  runAllDueUploads,
  fetchRenderedVideos,
  deleteRenderedVideo,
  uploadDirectVideos,
  importZipToPublisher,
  startYouTubeOAuth,
} from '@/lib/shortsApi';
import { API_BASE_URL } from '@/lib/constants';

// ─── Confirm Delete Modal ──────────────────────────────────────────────────────

function ConfirmModal({
  title,
  message,
  onConfirm,
  onCancel,
}: {
  title: string;
  message: string;
  onConfirm: () => void;
  onCancel: () => void;
}) {
  return (
    <div className="fixed inset-0 z-50 bg-black/75 backdrop-blur-sm flex items-center justify-center p-4">
      <div className="bg-zinc-900 border border-zinc-700 rounded-2xl p-6 max-w-sm w-full shadow-2xl">
        <h3 className="text-lg font-bold text-white mb-2">{title}</h3>
        <p className="text-sm text-zinc-400 mb-6">{message}</p>
        <div className="flex gap-3">
          <button
            onClick={onCancel}
            className="flex-1 py-2.5 px-4 rounded-xl bg-zinc-800 text-zinc-300 text-sm font-medium hover:bg-zinc-700 transition-colors"
          >
            Cancel
          </button>
          <button
            onClick={onConfirm}
            className="flex-1 py-2.5 px-4 rounded-xl bg-rose-600 text-white text-sm font-bold hover:bg-rose-500 transition-colors"
          >
            Delete
          </button>
        </div>
      </div>
    </div>
  );
}

// ─── Channel Credentials / Settings Modal ──────────────────────────────────────

function ChannelCredentialsModal({
  channel,
  onClose,
  onUpdated,
}: {
  channel: ChannelItem;
  onClose: () => void;
  onUpdated: () => void;
}) {
  const [credentialsText, setCredentialsText] = useState(channel.credentials_json || '{}');
  const [channelName, setChannelName] = useState(channel.name);
  const [niche, setNiche] = useState(channel.niche || 'general');
  const [audience, setAudience] = useState(channel.target_audience || 'US');
  const [isSaving, setIsSaving] = useState(false);
  const [isStartingOAuth, setIsStartingOAuth] = useState(false);
  const [oauthStatus, setOauthStatus] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const isConfigured =
    channel.credentials_json &&
    channel.credentials_json.trim() !== '{}' &&
    channel.credentials_json.trim() !== '';

  const handleStartOAuth = async () => {
    setIsStartingOAuth(true);
    setOauthStatus(null);
    setError(null);
    try {
      const res = await startYouTubeOAuth(channel.id);
      setOauthStatus(res.message);
    } catch (err: any) {
      setError(err.message || 'Failed to start Google sign-in flow');
    } finally {
      setIsStartingOAuth(false);
    }
  };

  const handleSave = async () => {
    setIsSaving(true);
    setError(null);
    try {
      let parsed = {};
      if (credentialsText.trim()) {
        try {
          parsed = JSON.parse(credentialsText.trim());
        } catch (e) {
          throw new Error('Invalid JSON. Please ensure your OAuth credentials are valid JSON format.');
        }
      }
      await updateChannel(channel.id, {
        name: channelName.trim() || channel.name,
        niche,
        target_audience: audience,
        credentials: parsed,
      });
      onUpdated();
      onClose();
    } catch (err: any) {
      setError(err.message || 'Failed to update credentials');
    } finally {
      setIsSaving(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 bg-black/80 backdrop-blur-md flex items-center justify-center p-4">
      <div className="bg-zinc-900 border border-zinc-700 rounded-3xl p-6 max-w-xl w-full shadow-2xl max-h-[90vh] overflow-y-auto">
        <div className="flex items-center justify-between mb-5">
          <div className="flex items-center gap-3">
            <div className={`w-10 h-10 rounded-xl flex items-center justify-center ${channel.platform === 'youtube' ? 'bg-rose-500/20 text-rose-400' : 'bg-pink-500/20 text-pink-400'}`}>
              {channel.platform === 'youtube' ? <YoutubeIcon className="w-5 h-5" /> : <InstagramIcon className="w-5 h-5" />}
            </div>
            <div>
              <h3 className="text-lg font-bold text-white flex items-center gap-2">
                {channel.name} Settings
                <span className={`text-[10px] px-2 py-0.5 rounded-full font-medium ${isConfigured ? 'bg-emerald-500/20 text-emerald-400 border border-emerald-500/30' : 'bg-amber-500/20 text-amber-400 border border-amber-500/30'}`}>
                  {isConfigured ? '● Live OAuth Connected' : '○ Sandbox / Demo'}
                </span>
              </h3>
              <p className="text-xs text-zinc-400">Configure channel name and live posting credentials</p>
            </div>
          </div>
          <button onClick={onClose} className="p-2 rounded-xl bg-zinc-800 hover:bg-zinc-700 text-zinc-400 transition-colors">
            <X className="w-4 h-4" />
          </button>
        </div>

        <div className="space-y-4">
          <div>
            <label className="block text-xs font-semibold text-zinc-300 mb-1">Channel Display Name</label>
            <input
              type="text"
              value={channelName}
              onChange={(e) => setChannelName(e.target.value)}
              className="w-full bg-zinc-950 border border-zinc-700 rounded-xl px-3 py-2 text-sm text-white focus:outline-none focus:border-violet-500"
            />
          </div>

          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="block text-xs font-semibold text-zinc-300 mb-1">Niche</label>
              <select
                value={niche}
                onChange={(e) => setNiche(e.target.value)}
                className="w-full bg-zinc-950 border border-zinc-700 rounded-xl px-3 py-2 text-xs text-white focus:outline-none"
              >
                {['story', 'gaming', 'motivation', 'money', 'cartoon', 'general'].map((n) => (
                  <option key={n} value={n}>{n.toUpperCase()}</option>
                ))}
              </select>
            </div>
            <div>
              <label className="block text-xs font-semibold text-zinc-300 mb-1">Target Audience</label>
              <select
                value={audience}
                onChange={(e) => setAudience(e.target.value)}
                className="w-full bg-zinc-950 border border-zinc-700 rounded-xl px-3 py-2 text-xs text-white focus:outline-none"
              >
                <option value="US">🇺🇸 US Audience</option>
                <option value="IN">🇮🇳 Indian Audience</option>
                <option value="Global">🌍 Global Audience</option>
              </select>
            </div>
          </div>

          {/* Platform Specific Instructions */}
          {channel.platform === 'youtube' ? (
            <div className="bg-zinc-950/80 border border-zinc-800 rounded-2xl p-4 space-y-3">
              <div className="flex items-center gap-2 text-xs font-bold text-rose-400">
                <ShieldCheck className="w-4 h-4" />
                How to enable Live YouTube Uploads:
              </div>
              <ol className="text-xs text-zinc-400 space-y-1.5 list-decimal pl-4 leading-relaxed">
                <li>Go to <a href="https://console.cloud.google.com/" target="_blank" rel="noreferrer" className="text-violet-400 underline">Google Cloud Console</a> & create/select a project.</li>
                <li>Enable <strong>YouTube Data API v3</strong>.</li>
                <li>Go to <em>APIs & Services &gt; Credentials</em>, create <strong>OAuth 2.0 Client ID</strong> (Desktop app).</li>
                <li>
                  <strong>1-Click Instant Authorization:</strong>
                  <div className="mt-2 mb-2">
                    <button
                      type="button"
                      onClick={handleStartOAuth}
                      disabled={isStartingOAuth}
                      className="w-full py-2.5 px-4 rounded-xl bg-gradient-to-r from-rose-600 to-amber-600 text-white text-xs font-bold hover:opacity-95 transition-all flex items-center justify-center gap-2 shadow-lg shadow-rose-500/20"
                    >
                      {isStartingOAuth ? <RefreshCw className="w-3.5 h-3.5 animate-spin" /> : <Zap className="w-3.5 h-3.5" />}
                      {isStartingOAuth ? 'Starting Google Sign-In...' : '1-Click Google Sign-In (Authorize YouTube)'}
                    </button>
                    {oauthStatus && (
                      <p className="text-[11px] text-emerald-400 mt-2 p-2.5 bg-emerald-500/10 border border-emerald-500/30 rounded-xl leading-relaxed">
                        {oauthStatus}
                      </p>
                    )}
                  </div>
                </li>
                <li>
                  Or run this command in terminal to link your channel:
                  <div className="mt-1.5 p-2 bg-zinc-900 rounded-lg text-[11px] font-mono text-emerald-400 border border-zinc-700 select-all">
                    python -m app.pipeline.publisher.auth_youtube --secrets client_secret.json --id {channel.id}
                  </div>
                </li>
                <li>Or paste your authorized credentials JSON directly below:</li>
              </ol>
            </div>
          ) : (
            <div className="bg-zinc-950/80 border border-zinc-800 rounded-2xl p-4 space-y-2">
              <div className="flex items-center gap-2 text-xs font-bold text-pink-400">
                <ShieldCheck className="w-4 h-4" />
                How to enable Live Instagram Reels:
              </div>
              <p className="text-xs text-zinc-400 leading-relaxed">
                Provide your Meta Graph API credentials: <code className="text-zinc-200 bg-zinc-800 px-1 py-0.5 rounded">ig_user_id</code> and a Page Access Token with <code className="text-zinc-200 bg-zinc-800 px-1 py-0.5 rounded">instagram_content_publish</code> permission.
              </p>
            </div>
          )}

          <div>
            <label className="block text-xs font-semibold text-zinc-300 mb-1.5 flex items-center justify-between">
              <span>Credentials JSON</span>
              <span className="text-[10px] text-zinc-500 font-normal">Stored securely in SQLite studio.db</span>
            </label>
            <textarea
              rows={5}
              value={credentialsText}
              onChange={(e) => setCredentialsText(e.target.value)}
              placeholder={channel.platform === 'youtube' ? '{\n  "client_id": "...",\n  "client_secret": "...",\n  "refresh_token": "..."\n}' : '{\n  "ig_user_id": "178414...",\n  "access_token": "EAAB..."\n}'}
              className="w-full bg-zinc-950 border border-zinc-700 rounded-xl p-3 text-xs font-mono text-zinc-300 placeholder-zinc-600 focus:outline-none focus:border-violet-500 leading-relaxed"
            />
          </div>

          {error && (
            <div className="p-3 bg-rose-500/10 border border-rose-500/30 rounded-xl text-xs text-rose-400">{error}</div>
          )}

          <div className="flex gap-3 pt-2">
            <button
              onClick={onClose}
              className="flex-1 py-2.5 px-4 rounded-xl bg-zinc-800 text-zinc-300 text-xs font-semibold hover:bg-zinc-700 transition-colors"
            >
              Cancel
            </button>
            <button
              onClick={handleSave}
              disabled={isSaving}
              className="flex-1 py-2.5 px-4 rounded-xl bg-gradient-to-r from-violet-600 to-indigo-600 text-white text-xs font-bold hover:opacity-95 transition-all disabled:opacity-50 flex items-center justify-center gap-1.5"
            >
              {isSaving ? <RefreshCw className="w-3.5 h-3.5 animate-spin" /> : <Check className="w-3.5 h-3.5" />}
              Save Channel Settings
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}

// ─── Manual ZIP Import Modal ───────────────────────────────────────────────────

function ManualImportModal({
  channels,
  onClose,
  onImported,
}: {
  channels: ChannelItem[];
  onClose: () => void;
  onImported: (count: number) => void;
}) {
  const [zipFile, setZipFile] = useState<File | null>(null);
  const [niche, setNiche] = useState('general');
  const [language, setLanguage] = useState('en');
  const [platform, setPlatform] = useState('youtube');
  const [privacy, setPrivacy] = useState('unlisted');
  const [channelId, setChannelId] = useState('');
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const fileRef = useRef<HTMLInputElement>(null);

  const handleImport = async () => {
    if (!zipFile) {
      setError('Please select a ZIP file containing video files.');
      return;
    }
    setIsLoading(true);
    setError(null);
    try {
      const res = await importZipToPublisher(zipFile, {
        niche,
        language,
        channel_id: channelId || undefined,
        platform,
        privacy,
      });
      onImported(res.imported_count);
      onClose();
    } catch (err: any) {
      setError(err.message || 'Import failed');
    } finally {
      setIsLoading(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 bg-black/75 backdrop-blur-sm flex items-center justify-center p-4">
      <div className="bg-zinc-900 border border-zinc-800 rounded-3xl p-6 max-w-lg w-full shadow-2xl max-h-[90vh] overflow-y-auto">
        <div className="flex items-center justify-between mb-5">
          <div className="flex items-center gap-3">
            <div className="w-10 h-10 rounded-xl bg-gradient-to-tr from-violet-500 to-indigo-500 flex items-center justify-center">
              <Archive className="w-5 h-5 text-white" />
            </div>
            <div>
              <h3 className="text-lg font-bold text-white">ZIP Bundle Import</h3>
              <p className="text-xs text-zinc-400">Extract and import an archive of videos</p>
            </div>
          </div>
          <button onClick={onClose} className="p-2 rounded-xl bg-zinc-800 hover:bg-zinc-700 text-zinc-400 transition-colors">
            <X className="w-4 h-4" />
          </button>
        </div>

        <div className="space-y-4">
          <div>
            <label className="block text-xs font-semibold text-zinc-300 mb-2">ZIP Archive</label>
            <div
              onClick={() => fileRef.current?.click()}
              className={`border-2 border-dashed rounded-xl p-6 text-center cursor-pointer transition-all ${
                zipFile ? 'border-emerald-500/50 bg-emerald-500/5' : 'border-zinc-700 hover:border-zinc-500 bg-zinc-950/50'
              }`}
            >
              {zipFile ? (
                <div>
                  <Archive className="w-8 h-8 text-emerald-400 mx-auto mb-2" />
                  <p className="text-sm font-semibold text-emerald-300">{zipFile.name}</p>
                  <p className="text-xs text-zinc-500">{(zipFile.size / 1024 / 1024).toFixed(1)} MB</p>
                </div>
              ) : (
                <div>
                  <Archive className="w-8 h-8 text-zinc-500 mx-auto mb-2" />
                  <p className="text-sm text-zinc-400">Click to select ZIP file</p>
                  <p className="text-xs text-zinc-600 mt-1">ZIP containing MP4/MOV/MKV videos</p>
                </div>
              )}
            </div>
            <input
              ref={fileRef}
              type="file"
              accept=".zip"
              className="hidden"
              onChange={(e) => setZipFile(e.target.files?.[0] || null)}
            />
          </div>

          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="block text-xs font-semibold text-zinc-400 mb-1.5">Niche</label>
              <select
                value={niche}
                onChange={(e) => setNiche(e.target.value)}
                className="w-full bg-zinc-950 border border-zinc-700 rounded-xl px-3 py-2 text-sm text-white focus:outline-none"
              >
                {['story', 'gaming', 'motivation', 'money', 'cartoon', 'general'].map((n) => (
                  <option key={n} value={n}>{n.toUpperCase()}</option>
                ))}
              </select>
            </div>
            <div>
              <label className="block text-xs font-semibold text-zinc-400 mb-1.5">Language</label>
              <select
                value={language}
                onChange={(e) => setLanguage(e.target.value)}
                className="w-full bg-zinc-950 border border-zinc-700 rounded-xl px-3 py-2 text-sm text-white focus:outline-none"
              >
                <option value="en">English</option>
                <option value="hi">Hindi</option>
              </select>
            </div>
          </div>

          {error && (
            <div className="p-3 bg-rose-500/10 border border-rose-500/30 rounded-xl text-xs text-rose-400">{error}</div>
          )}

          <button
            onClick={handleImport}
            disabled={isLoading}
            className="w-full py-3 px-4 rounded-xl bg-gradient-to-r from-violet-500 to-indigo-500 text-white font-bold text-sm shadow-lg hover:opacity-95 transition-all flex items-center justify-center gap-2 disabled:opacity-50"
          >
            {isLoading ? (
              <>
                <div className="w-4 h-4 border-2 border-white/30 border-t-white rounded-full animate-spin" />
                Extracting &amp; Importing...
              </>
            ) : (
              <>
                <Upload className="w-4 h-4" />
                Import ZIP Videos
              </>
            )}
          </button>
        </div>
      </div>
    </div>
  );
}

// ─── Main PublisherHub Component ───────────────────────────────────────────────

export function PublisherHub() {
  const [channels, setChannels] = useState<ChannelItem[]>([]);
  const [queue, setQueue] = useState<QueueItem[]>([]);
  const [renderedVideos, setRenderedVideos] = useState<RenderedVideo[]>([]);
  const [selectedVideoIds, setSelectedVideoIds] = useState<string[]>([]);
  const [schedulerStatus, setSchedulerStatus] = useState<SchedulerStatus | null>(null);

  // Filter tabs for videos
  const [videoFilter, setVideoFilter] = useState<'all' | 'pc' | 'studio'>('all');

  // Schedule configuration states
  const [targetPlatform, setTargetPlatform] = useState<'youtube' | 'instagram'>('youtube');
  const [selectedChannelId, setSelectedChannelId] = useState<string>('');
  const [privacy, setPrivacy] = useState<'unlisted' | 'public' | 'private'>('unlisted');
  const [timeSlot, setTimeSlot] = useState<string>('daily_10pm');
  const [customStartDate, setCustomStartDate] = useState<string>('');
  const [customIntervalHours, setCustomIntervalHours] = useState<number>(4.0);

  // New channel modal/form state
  const [showAddChannel, setShowAddChannel] = useState(false);
  const [newChannelName, setNewChannelName] = useState('');
  const [newChannelPlatform, setNewChannelPlatform] = useState<'youtube' | 'instagram'>('youtube');
  const [newChannelNiche, setNewChannelNiche] = useState('story');
  const [newChannelAudience, setNewChannelAudience] = useState('US');

  // Modals
  const [editingChannel, setEditingChannel] = useState<ChannelItem | null>(null);
  const [showImportModal, setShowImportModal] = useState(false);
  const [isLoading, setIsLoading] = useState(false);
  const [isUploadingPC, setIsUploadingPC] = useState(false);
  const [actionMessage, setActionMessage] = useState<string | null>(null);

  // Confirm delete state
  const [confirmDelete, setConfirmDelete] = useState<{ type: string; id: string; label: string } | null>(null);
  const [editingVideoId, setEditingVideoId] = useState<string | null>(null);

  // File input ref for direct PC video upload
  const pcFileInputRef = useRef<HTMLInputElement>(null);

  const loadData = async () => {
    setIsLoading(true);
    try {
      const [chData, qData, vidData, sData] = await Promise.all([
        fetchChannels(),
        fetchPublishQueue(),
        fetchRenderedVideos(),
        fetchSchedulerStatus(),
      ]);
      setChannels(chData);
      setQueue(qData);
      setRenderedVideos(vidData);
      setSchedulerStatus(sData);

      if (chData.length > 0 && !selectedChannelId) {
        setSelectedChannelId(chData[0].id);
      }
    } catch (err) {
      console.error('Failed to load publisher data:', err);
    } finally {
      setIsLoading(false);
    }
  };

  useEffect(() => {
    loadData();
    // Poll queue and scheduler status every 20 seconds
    const interval = setInterval(() => {
      Promise.all([fetchPublishQueue(), fetchSchedulerStatus()]).then(([q, s]) => {
        setQueue(q);
        setSchedulerStatus(s);
      }).catch(() => {});
    }, 20000);
    return () => clearInterval(interval);
  }, []);

  // Handle direct file upload from PC
  const handleDirectPCFiles = async (files: FileList | null) => {
    if (!files || files.length === 0) return;
    const fileArray = Array.from(files);

    setIsUploadingPC(true);
    setActionMessage(null);
    try {
      const res = await uploadDirectVideos(fileArray, {
        niche: 'general',
        language: 'en',
        channel_id: selectedChannelId || undefined,
        platform: targetPlatform,
        privacy: privacy,
        auto_schedule: false,
      });

      const newIds = res.videos.map((v) => v.video_id);
      setSelectedVideoIds((prev) => Array.from(new Set([...prev, ...newIds])));
      setActionMessage(`🎉 Successfully uploaded ${res.imported_count} video(s) from PC! They are now selected.`);
      loadData();
    } catch (err: any) {
      alert(err.message || 'PC Video Upload failed');
    } finally {
      setIsUploadingPC(false);
      if (pcFileInputRef.current) pcFileInputRef.current.value = '';
    }
  };

  const handleAddChannel = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!newChannelName.trim()) return;

    try {
      await createChannel({
        name: newChannelName.trim(),
        platform: newChannelPlatform,
        niche: newChannelNiche,
        target_audience: newChannelAudience,
      });
      setShowAddChannel(false);
      setNewChannelName('');
      setActionMessage(`✅ Channel "${newChannelName}" added!`);
      loadData();
    } catch (err: any) {
      alert(err.message || 'Failed to add channel');
    }
  };

  const handleDeleteVideo = async (videoId: string) => {
    try {
      await deleteRenderedVideo(videoId);
      setSelectedVideoIds((prev) => prev.filter((id) => id !== videoId));
      setActionMessage('🗑️ Video removed from library.');
      loadData();
    } catch (err: any) {
      alert(err.message || 'Failed to delete video');
    }
  };

  const handleDeleteQueueItem = async (queueId: string) => {
    try {
      await deleteQueueItem(queueId);
      setActionMessage('🗑️ Scheduled post removed.');
      loadData();
    } catch (err: any) {
      alert(err.message || 'Failed to remove queue item');
    }
  };

  const handleDeleteChannel = async (channelId: string) => {
    try {
      await deleteChannel(channelId);
      setActionMessage('🗑️ Channel removed.');
      loadData();
    } catch (err: any) {
      alert(err.message || 'Failed to delete channel');
    }
  };

  const handleConfirmDelete = async () => {
    if (!confirmDelete) return;
    if (confirmDelete.type === 'video') await handleDeleteVideo(confirmDelete.id);
    else if (confirmDelete.type === 'queue') await handleDeleteQueueItem(confirmDelete.id);
    else if (confirmDelete.type === 'channel') await handleDeleteChannel(confirmDelete.id);
    setConfirmDelete(null);
  };

  // Filtered videos calculation
  const filteredVideos = renderedVideos.filter((vid) => {
    const isPc = vid.project_id === 'pc_upload' || vid.project_id === 'manual_import' || (vid as any).settings?.source === 'pc_upload';
    if (videoFilter === 'pc') return isPc;
    if (videoFilter === 'studio') return !isPc;
    return true;
  });

  const handleSelectAllVideos = () => {
    const currentFilteredIds = filteredVideos.map((v) => v.id);
    const allSelected = currentFilteredIds.every((id) => selectedVideoIds.includes(id));
    if (allSelected) {
      setSelectedVideoIds((prev) => prev.filter((id) => !currentFilteredIds.includes(id)));
    } else {
      setSelectedVideoIds((prev) => Array.from(new Set([...prev, ...currentFilteredIds])));
    }
  };

  const handleToggleVideo = (id: string) => {
    setSelectedVideoIds((prev) =>
      prev.includes(id) ? prev.filter((item) => item !== id) : [...prev, id]
    );
  };

  const handleBulkSchedule = async () => {
    if (selectedVideoIds.length === 0) {
      alert('Please select at least one video to schedule.');
      return;
    }

    try {
      const ids = await scheduleBulkUpload(
        selectedVideoIds,
        targetPlatform,
        selectedChannelId || undefined,
        privacy,
        timeSlot,
        customStartDate ? new Date(customStartDate).toISOString() : undefined,
        timeSlot === 'custom' ? customIntervalHours : undefined
      );
      setActionMessage(`🚀 Successfully scheduled ${ids.length} videos! Daily auto-publisher will deploy them on schedule.`);
      setSelectedVideoIds([]);
      loadData();
    } catch (err: any) {
      alert(err.message || 'Failed to queue videos');
    }
  };

  const handleRunSingle = async (queueId: string) => {
    try {
      await runSingleQueueUpload(queueId);
      setActionMessage('⚡ Upload triggered!');
      loadData();
    } catch (err: any) {
      alert(err.message || 'Upload failed');
    }
  };

  const handleRunAllDue = async () => {
    try {
      const res = await runAllDueUploads();
      setActionMessage(`✅ Executed ${res.executed_count || 0} due upload(s).`);
      loadData();
    } catch (err: any) {
      alert(err.message || 'Trigger failed');
    }
  };

  const statusColors: Record<string, string> = {
    pending: 'text-amber-400 bg-amber-500/10 border-amber-500/30',
    uploading: 'text-blue-400 bg-blue-500/10 border-blue-500/30',
    published: 'text-emerald-400 bg-emerald-500/10 border-emerald-500/30',
    failed: 'text-rose-400 bg-rose-500/10 border-rose-500/30',
  };

  const statusIcons: Record<string, React.ReactNode> = {
    pending: <Clock className="w-3 h-3" />,
    uploading: <RefreshCw className="w-3 h-3 animate-spin" />,
    published: <CheckCircle2 className="w-3 h-3" />,
    failed: <AlertCircle className="w-3 h-3" />,
  };

  return (
    <div className="w-full max-w-6xl mx-auto space-y-8">
      <VideoTimelineEditorModal
        isOpen={Boolean(editingVideoId)}
        onClose={() => setEditingVideoId(null)}
        target={editingVideoId ? { kind: 'video', videoId: editingVideoId } : null}
        onSaved={(res) => {
          const edited = res as VideoEditRenderResult;
          setRenderedVideos((prev) =>
            prev.map((v) =>
              v.id === edited.video_id
                ? {
                    ...v,
                    title: edited.title,
                    hook_text: edited.hook_text,
                    duration: edited.duration,
                    url: edited.video_url,
                  }
                : v
            )
          );
          setActionMessage(`✂️ Updated "${edited.title}" (${edited.duration}s)`);
        }}
      />
      {/* Hidden Multi-file PC Video Input */}
      <input
        ref={pcFileInputRef}
        type="file"
        multiple
        accept="video/mp4,video/quicktime,video/webm,video/x-matroska,video/avi"
        className="hidden"
        onChange={(e) => handleDirectPCFiles(e.target.files)}
      />

      {/* Confirm Delete Modal */}
      {confirmDelete && (
        <ConfirmModal
          title="Confirm Deletion"
          message={`Are you sure you want to delete "${confirmDelete.label}"? This cannot be undone.`}
          onConfirm={handleConfirmDelete}
          onCancel={() => setConfirmDelete(null)}
        />
      )}

      {/* Channel Credentials Modal */}
      {editingChannel && (
        <ChannelCredentialsModal
          channel={editingChannel}
          onClose={() => setEditingChannel(null)}
          onUpdated={() => {
            setActionMessage(`✅ Updated credentials for "${editingChannel.name}"`);
            loadData();
          }}
        />
      )}

      {/* Manual ZIP Import Modal */}
      {showImportModal && (
        <ManualImportModal
          channels={channels}
          onClose={() => setShowImportModal(false)}
          onImported={(count) => {
            setActionMessage(`✅ ${count} video(s) imported from ZIP successfully!`);
            loadData();
          }}
        />
      )}

      {/* Header Banner */}
      <div className="bg-zinc-900/90 border border-zinc-800 rounded-3xl p-6 md:p-8 flex flex-col md:flex-row items-center justify-between gap-6 backdrop-blur-xl shadow-2xl">
        <div className="flex items-center gap-4">
          <div className="w-12 h-12 rounded-2xl bg-gradient-to-tr from-rose-500 via-amber-500 to-violet-600 flex items-center justify-center shadow-lg shadow-rose-500/20">
            <Send className="w-6 h-6 text-white" />
          </div>
          <div>
            <h2 className="text-xl font-bold text-white tracking-tight">Bulk Publisher &amp; Autonomous Daily Scheduler</h2>
            <p className="text-xs text-zinc-400">
              Pick videos from your PC and Clipping Studio, assign channels, and automate daily releases on YouTube &amp; Instagram.
            </p>
          </div>
        </div>

        <div className="flex items-center gap-3">
          <button
            onClick={() => pcFileInputRef.current?.click()}
            disabled={isUploadingPC}
            className="px-4 py-2.5 rounded-xl bg-gradient-to-r from-violet-600 to-indigo-600 text-white text-xs font-bold shadow-lg shadow-violet-500/20 hover:opacity-95 transition-all flex items-center gap-2"
          >
            {isUploadingPC ? (
              <RefreshCw className="w-3.5 h-3.5 animate-spin" />
            ) : (
              <FolderUp className="w-3.5 h-3.5" />
            )}
            {isUploadingPC ? 'Uploading Videos...' : 'Upload from PC'}
          </button>

          <button
            onClick={() => setShowImportModal(true)}
            className="px-3.5 py-2.5 rounded-xl bg-zinc-800 hover:bg-zinc-700 text-zinc-300 text-xs font-semibold transition-all flex items-center gap-1.5"
            title="Import ZIP Bundle"
          >
            <Archive className="w-3.5 h-3.5 text-zinc-400" />
            ZIP
          </button>

          <button
            onClick={loadData}
            disabled={isLoading}
            className="p-2.5 rounded-xl bg-zinc-800 hover:bg-zinc-700 text-zinc-300 transition-colors"
            title="Refresh Data"
          >
            <RefreshCw className={`w-4 h-4 ${isLoading ? 'animate-spin' : ''}`} />
          </button>

          <button
            onClick={handleRunAllDue}
            className="px-4 py-2.5 rounded-xl bg-gradient-to-r from-emerald-500 to-teal-500 text-white text-xs font-bold shadow-lg shadow-emerald-500/20 hover:opacity-95 transition-all flex items-center gap-2"
          >
            <Play className="w-3.5 h-3.5 fill-current" />
            Run Due Uploads
          </button>
        </div>
      </div>

      {/* Autonomous Background Status Card */}
      <div className="bg-emerald-950/20 border border-emerald-500/30 rounded-2xl p-4 flex flex-col md:flex-row items-start md:items-center justify-between gap-4">
        <div className="flex items-center gap-3">
          <div className="w-3 h-3 rounded-full bg-emerald-400 animate-pulse" />
          <div>
            <p className="text-xs font-bold text-white flex items-center gap-2">
              Autonomous Daily Publisher Active
              <span className="text-[10px] text-emerald-400 bg-emerald-500/10 px-2 py-0.5 rounded-full font-mono">30s Heartbeat</span>
            </p>
            <p className="text-[11px] text-zinc-400 mt-0.5">
              The backend automatically monitors the queue and uploads scheduled videos at their designated daily times.
            </p>
          </div>
        </div>

        <div className="flex items-center gap-4 text-xs font-medium text-zinc-300 bg-zinc-900/80 px-4 py-2 rounded-xl border border-zinc-800">
          <div>
            <span className="text-zinc-500 text-[10px] block">Pending Queue</span>
            <span className="font-bold text-amber-400">{schedulerStatus?.pending_count || 0}</span>
          </div>
          <div className="h-6 w-px bg-zinc-800" />
          <div>
            <span className="text-zinc-500 text-[10px] block">Published</span>
            <span className="font-bold text-emerald-400">{schedulerStatus?.published_count || 0}</span>
          </div>
          <div className="h-6 w-px bg-zinc-800" />
          <div>
            <span className="text-zinc-500 text-[10px] block">Next Release</span>
            <span className="font-bold text-white">
              {schedulerStatus?.next_scheduled_time
                ? new Date(schedulerStatus.next_scheduled_time).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })
                : 'None pending'}
            </span>
          </div>
        </div>
      </div>

      {/* Action Message */}
      {actionMessage && (
        <div className="bg-emerald-500/10 border border-emerald-500/30 rounded-2xl px-5 py-3.5 flex items-center justify-between">
          <span className="text-sm text-emerald-300 font-medium">{actionMessage}</span>
          <button onClick={() => setActionMessage(null)} className="text-zinc-500 hover:text-zinc-300">
            <X className="w-4 h-4" />
          </button>
        </div>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        {/* LEFT COLUMN: Channels + Schedule Config */}
        <div className="lg:col-span-1 space-y-6">
          {/* Channel Manager */}
          <div className="bg-zinc-900/80 border border-zinc-800 rounded-2xl p-5">
            <div className="flex items-center justify-between mb-4">
              <h3 className="text-sm font-bold text-white flex items-center gap-2">
                <Tv className="w-4 h-4 text-violet-400" />
                Connected Channels
              </h3>
              <button
                onClick={() => setShowAddChannel(!showAddChannel)}
                className="p-1.5 rounded-lg bg-zinc-800 hover:bg-zinc-700 text-zinc-400 hover:text-white transition-colors"
                title="Add New Channel"
              >
                <Plus className="w-3.5 h-3.5" />
              </button>
            </div>

            {showAddChannel && (
              <form onSubmit={handleAddChannel} className="mb-4 space-y-2.5 p-3.5 bg-zinc-950/80 rounded-xl border border-zinc-800">
                <input
                  type="text"
                  value={newChannelName}
                  onChange={(e) => setNewChannelName(e.target.value)}
                  placeholder="Channel name (e.g. Daily Tech US)"
                  required
                  className="w-full bg-zinc-900 border border-zinc-700 rounded-lg px-3 py-2 text-xs text-white placeholder-zinc-600 focus:outline-none focus:border-violet-500"
                />
                <div className="grid grid-cols-2 gap-2">
                  <select
                    value={newChannelPlatform}
                    onChange={(e) => setNewChannelPlatform(e.target.value as 'youtube' | 'instagram')}
                    className="bg-zinc-900 border border-zinc-700 rounded-lg px-2 py-2 text-xs text-white focus:outline-none"
                  >
                    <option value="youtube">YouTube</option>
                    <option value="instagram">Instagram</option>
                  </select>
                  <select
                    value={newChannelNiche}
                    onChange={(e) => setNewChannelNiche(e.target.value)}
                    className="bg-zinc-900 border border-zinc-700 rounded-lg px-2 py-2 text-xs text-white focus:outline-none"
                  >
                    {['story', 'gaming', 'motivation', 'money', 'cartoon', 'general'].map((n) => (
                      <option key={n} value={n}>{n.toUpperCase()}</option>
                    ))}
                  </select>
                </div>
                <select
                  value={newChannelAudience}
                  onChange={(e) => setNewChannelAudience(e.target.value)}
                  className="w-full bg-zinc-900 border border-zinc-700 rounded-lg px-2 py-2 text-xs text-white focus:outline-none"
                >
                  <option value="US">🇺🇸 US Audience</option>
                  <option value="IN">🇮🇳 Indian Audience</option>
                  <option value="Global">🌍 Global Audience</option>
                </select>
                <button
                  type="submit"
                  className="w-full py-2 rounded-lg bg-violet-600 text-white text-xs font-bold hover:bg-violet-500 transition-colors"
                >
                  Add Channel
                </button>
              </form>
            )}

            {channels.length === 0 ? (
              <div className="text-center py-6">
                <Globe className="w-8 h-8 text-zinc-700 mx-auto mb-2" />
                <p className="text-xs text-zinc-500">No channels connected yet.</p>
                <p className="text-xs text-zinc-600">Add YouTube or Instagram channels above.</p>
              </div>
            ) : (
              <div className="space-y-2">
                {channels.map((ch) => {
                  const hasCreds = ch.credentials_json && ch.credentials_json.trim() !== '{}' && ch.credentials_json.trim() !== '';
                  return (
                    <div
                      key={ch.id}
                      className="flex items-center justify-between p-3 rounded-xl bg-zinc-950/60 border border-zinc-800"
                    >
                      <div className="flex items-center gap-2.5 min-w-0">
                        {ch.platform === 'youtube' ? (
                          <YoutubeIcon className="w-4 h-4 text-rose-500 flex-shrink-0" />
                        ) : (
                          <InstagramIcon className="w-4 h-4 text-pink-400 flex-shrink-0" />
                        )}
                        <div className="min-w-0">
                          <div className="flex items-center gap-1.5">
                            <p className="text-xs font-semibold text-white truncate">{ch.name}</p>
                            <span className={`w-1.5 h-1.5 rounded-full ${hasCreds ? 'bg-emerald-400' : 'bg-amber-400'}`} title={hasCreds ? 'Live credentials configured' : 'Demo / Sandbox mode'} />
                          </div>
                          <p className="text-[10px] text-zinc-500">{ch.niche} · {ch.target_audience}</p>
                        </div>
                      </div>

                      <div className="flex items-center gap-1">
                        <button
                          onClick={() => setEditingChannel(ch)}
                          className="p-1.5 rounded-lg text-zinc-500 hover:text-violet-400 hover:bg-violet-500/10 transition-colors flex-shrink-0"
                          title="Configure Credentials"
                        >
                          <Key className="w-3.5 h-3.5" />
                        </button>
                        <button
                          onClick={() => setConfirmDelete({ type: 'channel', id: ch.id, label: ch.name })}
                          className="p-1.5 rounded-lg text-zinc-600 hover:text-rose-400 hover:bg-rose-500/10 transition-colors flex-shrink-0"
                          title="Delete Channel"
                        >
                          <Trash2 className="w-3.5 h-3.5" />
                        </button>
                      </div>
                    </div>
                  );
                })}
              </div>
            )}
          </div>

          {/* Schedule Config */}
          <div className="bg-zinc-900/80 border border-zinc-800 rounded-2xl p-5 space-y-4">
            <h3 className="text-sm font-bold text-white flex items-center gap-2">
              <Calendar className="w-4 h-4 text-amber-400" />
              Schedule &amp; Time Slot Settings
            </h3>

            <div className="space-y-3.5">
              <div>
                <label className="text-[10px] font-semibold text-zinc-400 uppercase tracking-wider mb-1.5 block">Target Platform</label>
                <div className="flex gap-2">
                  {(['youtube', 'instagram'] as const).map((p) => (
                    <button
                      key={p}
                      onClick={() => setTargetPlatform(p)}
                      className={`flex-1 flex items-center justify-center gap-1.5 py-2 rounded-lg text-xs font-semibold transition-all border ${
                        targetPlatform === p
                          ? p === 'youtube'
                            ? 'bg-rose-500/20 border-rose-500/50 text-rose-300'
                            : 'bg-pink-500/20 border-pink-500/50 text-pink-300'
                          : 'bg-zinc-950/50 border-zinc-800 text-zinc-500 hover:text-zinc-300'
                      }`}
                    >
                      {p === 'youtube' ? <YoutubeIcon className="w-3.5 h-3.5" /> : <InstagramIcon className="w-3.5 h-3.5" />}
                      {p === 'youtube' ? 'YouTube' : 'Instagram'}
                    </button>
                  ))}
                </div>
              </div>

              {channels.length > 0 && (
                <div>
                  <label className="text-[10px] font-semibold text-zinc-400 uppercase tracking-wider mb-1.5 block">Target Channel</label>
                  <select
                    value={selectedChannelId}
                    onChange={(e) => setSelectedChannelId(e.target.value)}
                    className="w-full bg-zinc-950 border border-zinc-700 rounded-xl px-3 py-2.5 text-xs text-white focus:outline-none focus:border-amber-500"
                  >
                    <option value="">No specific channel (Sandbox)</option>
                    {channels.filter((c) => c.platform === targetPlatform).map((ch) => {
                      const hasCreds = ch.credentials_json && ch.credentials_json.trim() !== '{}';
                      return (
                        <option key={ch.id} value={ch.id}>
                          {ch.name} {hasCreds ? '✓ (Live OAuth)' : '○ (Demo)'}
                        </option>
                      );
                    })}
                  </select>
                </div>
              )}

              <div>
                <label className="text-[10px] font-semibold text-zinc-400 uppercase tracking-wider mb-1.5 block">Visibility / Privacy</label>
                <select
                  value={privacy}
                  onChange={(e) => setPrivacy(e.target.value as any)}
                  className="w-full bg-zinc-950 border border-zinc-700 rounded-xl px-3 py-2.5 text-xs text-white focus:outline-none focus:border-amber-500"
                >
                  <option value="unlisted">🔗 Unlisted (link-only, recommended for safety)</option>
                  <option value="public">🌍 Public (instantly visible on channel)</option>
                  <option value="private">🔒 Private (only channel owner)</option>
                </select>
              </div>

              <div>
                <label className="text-[10px] font-semibold text-zinc-400 uppercase tracking-wider mb-1.5 block">Time Slot Cadence</label>
                <select
                  value={timeSlot}
                  onChange={(e) => setTimeSlot(e.target.value)}
                  className="w-full bg-zinc-950 border border-zinc-700 rounded-xl px-3 py-2.5 text-xs text-white focus:outline-none focus:border-amber-500"
                >
                  <optgroup label="Immediate Drop">
                    <option value="immediate">⚡ Immediate (Upload Right Away)</option>
                  </optgroup>
                  <optgroup label="Hourly Spacing">
                    <option value="every_1h">⏱️ Every 1 Hour</option>
                    <option value="every_2h">⏱️ Every 2 Hours</option>
                    <option value="every_3h">⏱️ Every 3 Hours</option>
                    <option value="every_4h">⏱️ Every 4 Hours</option>
                    <option value="every_6h">⏱️ Every 6 Hours</option>
                    <option value="every_12h">⏱️ Every 12 Hours</option>
                  </optgroup>
                  <optgroup label="Peak Daily Posting Hours">
                    <option value="daily_9am">🌅 Daily 9:00 AM (Morning Peak)</option>
                    <option value="daily_12pm">☀️ Daily 12:00 PM (Lunch Break)</option>
                    <option value="daily_3pm">🕒 Daily 3:00 PM (Afternoon Dip)</option>
                    <option value="daily_6pm">🌆 Daily 6:00 PM (Evening Rush)</option>
                    <option value="daily_8pm">🌙 Daily 8:00 PM (Prime Time)</option>
                    <option value="daily_10pm">🌌 Daily 10:00 PM (Late Night)</option>
                  </optgroup>
                  <optgroup label="Multi-Post Daily Slots">
                    <option value="daily_2x">🚀 2 Posts / Day (12:00 PM &amp; 8:00 PM)</option>
                    <option value="daily_3x">💥 3 Posts / Day (9:00 AM, 3:00 PM &amp; 9:00 PM)</option>
                  </optgroup>
                  <optgroup label="Custom Interval">
                    <option value="custom">🗓️ Custom Schedule &amp; Interval</option>
                  </optgroup>
                </select>
              </div>

              {/* Custom date & interval inputs */}
              {timeSlot === 'custom' && (
                <div className="p-3 bg-zinc-950/80 rounded-xl border border-zinc-800 space-y-3">
                  <div>
                    <label className="text-[10px] font-semibold text-zinc-400 block mb-1">Start Date &amp; Time</label>
                    <input
                      type="datetime-local"
                      value={customStartDate}
                      onChange={(e) => setCustomStartDate(e.target.value)}
                      className="w-full bg-zinc-900 border border-zinc-700 rounded-lg px-2.5 py-1.5 text-xs text-white focus:outline-none"
                    />
                  </div>
                  <div>
                    <label className="text-[10px] font-semibold text-zinc-400 block mb-1">Interval Between Posts (Hours)</label>
                    <input
                      type="number"
                      min="0.5"
                      max="72"
                      step="0.5"
                      value={customIntervalHours}
                      onChange={(e) => setCustomIntervalHours(parseFloat(e.target.value) || 4.0)}
                      className="w-full bg-zinc-900 border border-zinc-700 rounded-lg px-2.5 py-1.5 text-xs text-white focus:outline-none"
                    />
                  </div>
                </div>
              )}

              <button
                onClick={handleBulkSchedule}
                disabled={selectedVideoIds.length === 0}
                className="w-full py-3 rounded-xl bg-gradient-to-r from-amber-500 via-rose-500 to-violet-600 text-white text-xs font-bold hover:opacity-95 transition-all disabled:opacity-40 flex items-center justify-center gap-2 shadow-lg shadow-rose-500/10"
              >
                <Calendar className="w-3.5 h-3.5" />
                Schedule {selectedVideoIds.length > 0 ? `${selectedVideoIds.length} Selected Video${selectedVideoIds.length > 1 ? 's' : ''}` : 'Selected Videos'}
              </button>
            </div>
          </div>
        </div>

        {/* RIGHT COLUMN: Videos + Queue */}
        <div className="lg:col-span-2 space-y-6">
          {/* Direct PC Upload Dropzone */}
          <div
            onDragOver={(e) => e.preventDefault()}
            onDrop={(e) => {
              e.preventDefault();
              handleDirectPCFiles(e.dataTransfer.files);
            }}
            onClick={() => pcFileInputRef.current?.click()}
            className="border-2 border-dashed border-zinc-700 hover:border-violet-500 bg-zinc-900/60 hover:bg-violet-950/10 rounded-2xl p-6 text-center cursor-pointer transition-all flex flex-col items-center justify-center gap-2"
          >
            <div className="w-10 h-10 rounded-xl bg-violet-500/10 text-violet-400 flex items-center justify-center">
              <Upload className="w-5 h-5" />
            </div>
            <div>
              <p className="text-sm font-semibold text-white">
                Drag &amp; drop video files from your PC here, or <span className="text-violet-400 underline">browse</span>
              </p>
              <p className="text-xs text-zinc-500 mt-0.5">Supports multiple MP4, MOV, MKV, WebM files</p>
            </div>
          </div>

          {/* Ready Videos Library */}
          <div className="bg-zinc-900/80 border border-zinc-800 rounded-2xl p-5">
            <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 mb-4">
              <div>
                <h3 className="text-sm font-bold text-white flex items-center gap-2">
                  <Layers className="w-4 h-4 text-blue-400" />
                  Video Library (PC &amp; Clipping Studio)
                  {renderedVideos.length > 0 && (
                    <span className="text-[10px] font-normal text-zinc-400 bg-zinc-800 px-2 py-0.5 rounded-full">{renderedVideos.length}</span>
                  )}
                </h3>
                <p className="text-[11px] text-zinc-500 mt-0.5">Select videos to publish or schedule in bulk.</p>
              </div>

              {/* Filter Tabs & Select All */}
              <div className="flex items-center gap-2">
                <div className="flex bg-zinc-950 p-1 rounded-xl border border-zinc-800">
                  {(['all', 'pc', 'studio'] as const).map((f) => (
                    <button
                      key={f}
                      onClick={() => setVideoFilter(f)}
                      className={`px-2.5 py-1 rounded-lg text-[10px] font-semibold transition-all ${
                        videoFilter === f ? 'bg-zinc-800 text-white' : 'text-zinc-500 hover:text-zinc-300'
                      }`}
                    >
                      {f === 'all' ? 'All' : f === 'pc' ? '💻 PC' : '✨ Studio'}
                    </button>
                  ))}
                </div>

                {filteredVideos.length > 0 && (
                  <button
                    onClick={handleSelectAllVideos}
                    className="text-xs font-medium text-zinc-400 hover:text-white transition-colors px-3 py-1.5 rounded-lg bg-zinc-800 hover:bg-zinc-700"
                  >
                    {filteredVideos.every((v) => selectedVideoIds.includes(v.id)) ? 'Deselect All' : 'Select All'}
                  </button>
                )}
              </div>
            </div>

            {filteredVideos.length === 0 ? (
              <div className="text-center py-10">
                <Sparkles className="w-10 h-10 text-zinc-700 mx-auto mb-3" />
                <p className="text-sm text-zinc-500 font-medium">No videos found in this view.</p>
                <p className="text-xs text-zinc-600 mt-1">Click above to upload video files directly from your PC or create shorts in the Studio.</p>
              </div>
            ) : (
              <div className="space-y-2 max-h-80 overflow-y-auto pr-1">
                {filteredVideos.map((vid) => {
                  const isSelected = selectedVideoIds.includes(vid.id);
                  const isPc = vid.project_id === 'pc_upload' || vid.project_id === 'manual_import';

                  return (
                    <div
                      key={vid.id}
                      className={`flex items-center gap-3 p-3 rounded-xl cursor-pointer transition-all border ${
                        isSelected
                          ? 'bg-amber-500/10 border-amber-500/40'
                          : 'bg-zinc-950/50 border-zinc-800 hover:border-zinc-700'
                      }`}
                      onClick={() => handleToggleVideo(vid.id)}
                    >
                      <div className={`w-5 h-5 rounded-md border-2 flex items-center justify-center flex-shrink-0 transition-all ${
                        isSelected ? 'bg-amber-500 border-amber-500' : 'border-zinc-600'
                      }`}>
                        {isSelected && <CheckCircle2 className="w-3 h-3 text-white" />}
                      </div>

                      <div className="flex-1 min-w-0">
                        <p className="text-xs font-semibold text-white truncate">{vid.title}</p>
                        <div className="flex items-center gap-2 mt-0.5">
                          <span className={`text-[10px] px-1.5 py-0.5 rounded-full font-medium ${isPc ? 'text-violet-400 bg-violet-500/10' : 'text-amber-400 bg-amber-500/10'}`}>
                            {isPc ? '💻 PC Upload' : '✨ Clipping Studio'}
                          </span>
                          <span className={`text-[10px] px-1.5 py-0.5 rounded-full font-medium ${vid.language === 'en' ? 'text-blue-400 bg-blue-500/10' : 'text-orange-400 bg-orange-500/10'}`}>
                            {vid.language === 'en' ? '🇺🇸 EN' : '🇮🇳 HI'}
                          </span>
                          <span className="text-[10px] text-zinc-500">{vid.niche}</span>
                          {vid.duration > 0 && (
                            <span className="text-[10px] text-zinc-500">{Math.round(vid.duration)}s</span>
                          )}
                        </div>
                      </div>

                      <button
                        type="button"
                        onClick={(e) => {
                          e.stopPropagation();
                          setEditingVideoId(vid.id);
                        }}
                        className="p-1.5 rounded-lg text-zinc-400 hover:text-amber-300 hover:bg-amber-500/10 transition-colors flex-shrink-0"
                        title="Edit in Timeline (Trim / Cut / Captions)"
                      >
                        <Scissors className="w-3.5 h-3.5" />
                      </button>

                      {vid.url && (
                        <a
                          href={`${API_BASE_URL}${vid.url}`}
                          target="_blank"
                          rel="noopener noreferrer"
                          onClick={(e) => e.stopPropagation()}
                          className="p-1.5 rounded-lg text-zinc-500 hover:text-blue-400 hover:bg-blue-500/10 transition-colors flex-shrink-0"
                          title="Preview Video"
                        >
                          <Play className="w-3.5 h-3.5" />
                        </a>
                      )}

                      <button
                        onClick={(e) => {
                          e.stopPropagation();
                          setConfirmDelete({ type: 'video', id: vid.id, label: vid.title });
                        }}
                        className="p-1.5 rounded-lg text-zinc-600 hover:text-rose-400 hover:bg-rose-500/10 transition-colors flex-shrink-0"
                        title="Delete video"
                      >
                        <Trash2 className="w-3.5 h-3.5" />
                      </button>
                    </div>
                  );
                })}
              </div>
            )}
          </div>

          {/* Publish Queue */}
          <div className="bg-zinc-900/80 border border-zinc-800 rounded-2xl p-5">
            <h3 className="text-sm font-bold text-white mb-4 flex items-center gap-2">
              <Clock className="w-4 h-4 text-rose-400" />
              Automated Publish Queue
              {queue.length > 0 && (
                <span className="text-[10px] font-normal text-zinc-400 bg-zinc-800 px-2 py-0.5 rounded-full">{queue.length}</span>
              )}
            </h3>

            {queue.length === 0 ? (
              <div className="text-center py-8">
                <Calendar className="w-8 h-8 text-zinc-700 mx-auto mb-2" />
                <p className="text-xs text-zinc-500">No scheduled videos in queue.</p>
                <p className="text-xs text-zinc-600 mt-1">Select videos above and click "Schedule".</p>
              </div>
            ) : (
              <div className="space-y-2 max-h-96 overflow-y-auto pr-1">
                {queue.map((item) => (
                  <div
                    key={item.id}
                    className="flex items-center gap-3 p-3 rounded-xl bg-zinc-950/50 border border-zinc-800"
                  >
                    <div className="flex-1 min-w-0">
                      <p className="text-xs font-semibold text-white truncate">{item.video_title || 'Untitled'}</p>
                      <div className="flex items-center gap-2 mt-0.5">
                        {item.platform === 'youtube' ? (
                          <YoutubeIcon className="w-3 h-3 text-rose-400" />
                        ) : (
                          <InstagramIcon className="w-3 h-3 text-pink-400" />
                        )}
                        <span className="text-[10px] text-zinc-500">
                          {item.scheduled_time
                            ? new Date(item.scheduled_time).toLocaleString('en-US', { month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit' })
                            : 'Immediate'}
                        </span>
                      </div>
                    </div>

                    <span className={`px-2 py-0.5 rounded-full text-[10px] font-semibold border flex items-center gap-1 flex-shrink-0 ${statusColors[item.status] || 'text-zinc-400 bg-zinc-800 border-zinc-700'}`}>
                      {statusIcons[item.status]}
                      {item.status}
                    </span>

                    {item.external_url && (
                      <a
                        href={item.external_url}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="p-1.5 rounded-lg text-zinc-500 hover:text-emerald-400 transition-colors flex-shrink-0"
                        title="View Published Post"
                      >
                        <ExternalLink className="w-3.5 h-3.5" />
                      </a>
                    )}

                    {item.status === 'pending' && (
                      <button
                        onClick={() => handleRunSingle(item.id)}
                        className="p-1.5 rounded-lg text-zinc-500 hover:text-blue-400 hover:bg-blue-500/10 transition-colors flex-shrink-0"
                        title="Publish Now"
                      >
                        <Play className="w-3.5 h-3.5" />
                      </button>
                    )}

                    <button
                      onClick={() => setConfirmDelete({ type: 'queue', id: item.id, label: item.video_title || 'Queue item' })}
                      className="p-1.5 rounded-lg text-zinc-600 hover:text-rose-400 hover:bg-rose-500/10 transition-colors flex-shrink-0"
                      title="Remove from queue"
                    >
                      <Trash2 className="w-3.5 h-3.5" />
                    </button>
                  </div>
                ))}
              </div>
            )}
          </div>

          {/* Quick Guidance Banner */}
          <div className="bg-zinc-900/50 border border-zinc-800/60 rounded-2xl p-4 flex items-start gap-3">
            <ShieldCheck className="w-5 h-5 text-emerald-400 flex-shrink-0 mt-0.5" />
            <div>
              <p className="text-xs font-semibold text-zinc-300 mb-1">Autonomous Daily Releases:</p>
              <p className="text-[11px] text-zinc-500 leading-relaxed">
                As long as the Clipping backend server is running, scheduled videos are released autonomously at your chosen cadence (daily peak hours, hourly intervals, or multi-post slots). To enable live publishing on YouTube or Instagram, click the key icon on your channel to add your OAuth credentials.
              </p>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
