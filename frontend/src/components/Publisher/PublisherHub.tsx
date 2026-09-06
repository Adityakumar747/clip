'use client';

import React, { useState, useEffect } from 'react';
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
  ShieldCheck
} from 'lucide-react';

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
  fetchChannels,
  createChannel,
  fetchPublishQueue,
  scheduleBulkUpload,
  runSingleQueueUpload,
  runAllDueUploads,
  fetchRenderedVideos
} from '@/lib/shortsApi';

export function PublisherHub() {
  const [channels, setChannels] = useState<ChannelItem[]>([]);
  const [queue, setQueue] = useState<QueueItem[]>([]);
  const [renderedVideos, setRenderedVideos] = useState<any[]>([]);
  const [selectedVideoIds, setSelectedVideoIds] = useState<string[]>([]);

  // Schedule configuration states
  const [targetPlatform, setTargetPlatform] = useState<'youtube' | 'instagram'>('youtube');
  const [selectedChannelId, setSelectedChannelId] = useState<string>('');
  const [privacy, setPrivacy] = useState<'unlisted' | 'public' | 'private'>('unlisted');
  const [timeSlot, setTimeSlot] = useState<string>('daily_10pm');

  // New channel modal/form state
  const [showAddChannel, setShowAddChannel] = useState(false);
  const [newChannelName, setNewChannelName] = useState('');
  const [newChannelPlatform, setNewChannelPlatform] = useState<'youtube' | 'instagram'>('youtube');
  const [newChannelNiche, setNewChannelNiche] = useState('story');
  const [newChannelAudience, setNewChannelAudience] = useState('US');

  const [isLoading, setIsLoading] = useState(false);
  const [actionMessage, setActionMessage] = useState<string | null>(null);

  const loadData = async () => {
    setIsLoading(true);
    try {
      const [chData, qData, vidData] = await Promise.all([
        fetchChannels(),
        fetchPublishQueue(),
        fetchRenderedVideos(),
      ]);
      setChannels(chData);
      setQueue(qData);
      setRenderedVideos(vidData);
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
  }, []);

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
      setActionMessage(`Channel "${newChannelName}" added successfully!`);
      loadData();
    } catch (err: any) {
      alert(err.message || 'Failed to add channel');
    }
  };

  const handleSelectAllVideos = () => {
    if (selectedVideoIds.length === renderedVideos.length) {
      setSelectedVideoIds([]);
    } else {
      setSelectedVideoIds(renderedVideos.map((v) => v.id));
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
        timeSlot
      );
      setActionMessage(`Successfully queued ${ids.length} videos for publishing!`);
      setSelectedVideoIds([]);
      loadData();
    } catch (err: any) {
      alert(err.message || 'Failed to queue videos');
    }
  };

  const handleRunSingle = async (queueId: string) => {
    try {
      await runSingleQueueUpload(queueId);
      loadData();
    } catch (err: any) {
      alert(err.message || 'Upload failed');
    }
  };

  const handleRunAllDue = async () => {
    try {
      const res = await runAllDueUploads();
      setActionMessage(`Executed ${res.executed_count || 0} scheduled uploads.`);
      loadData();
    } catch (err: any) {
      alert(err.message || 'Trigger failed');
    }
  };

  return (
    <div className="w-full max-w-6xl mx-auto space-y-8">
      {/* Header Banner */}
      <div className="bg-zinc-900/90 border border-zinc-800 rounded-3xl p-6 md:p-8 flex flex-col md:flex-row items-center justify-between gap-6 backdrop-blur-xl shadow-2xl">
        <div className="flex items-center gap-4">
          <div className="w-12 h-12 rounded-2xl bg-gradient-to-tr from-rose-500 via-amber-500 to-violet-600 flex items-center justify-center shadow-lg shadow-rose-500/20">
            <Send className="w-6 h-6 text-white" />
          </div>
          <div>
            <h2 className="text-xl font-bold text-white tracking-tight">Bulk Publisher & Auto-Scheduler</h2>
            <p className="text-xs text-zinc-400">
              Bulk upload 30-40 Reels & Shorts to YouTube & Instagram with automated daily time slots (e.g. 10:00 PM).
            </p>
          </div>
        </div>

        <div className="flex items-center gap-3">
          <button
            onClick={loadData}
            disabled={isLoading}
            className="p-2.5 rounded-xl bg-zinc-800 hover:bg-zinc-700 text-zinc-300 transition-colors"
            title="Refresh"
          >
            <RefreshCw className={`w-4 h-4 ${isLoading ? 'animate-spin' : ''}`} />
          </button>
          <button
            onClick={handleRunAllDue}
            className="px-4 py-2.5 rounded-xl bg-gradient-to-r from-emerald-500 to-teal-500 text-white text-xs font-bold shadow-lg shadow-emerald-500/20 hover:opacity-95 transition-all flex items-center gap-2"
          >
            <Play className="w-3.5 h-3.5 fill-current" />
            <span>Upload All Due Items Now</span>
          </button>
        </div>
      </div>

      {actionMessage && (
        <div className="p-4 bg-emerald-500/10 border border-emerald-500/30 rounded-2xl text-xs text-emerald-400 flex items-center justify-between">
          <span>{actionMessage}</span>
          <button onClick={() => setActionMessage(null)} className="text-zinc-400 hover:text-white">
            ✕
          </button>
        </div>
      )}

      {/* Grid: Left Column = Channels & Queue, Right Column = Video Library */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-8">
        {/* Left (5 cols): Channels & Bulk Schedule Controls */}
        <div className="lg:col-span-5 space-y-6">
          {/* Channel Accounts Card */}
          <div className="bg-zinc-900/80 border border-zinc-800 rounded-3xl p-5 space-y-4">
            <div className="flex items-center justify-between border-b border-zinc-800 pb-3">
              <div className="flex items-center gap-2 text-xs font-bold text-white">
                <YoutubeIcon className="w-4 h-4 text-rose-500" />
                <span>Connected Channels & Accounts</span>
              </div>
              <button
                onClick={() => setShowAddChannel(!showAddChannel)}
                className="px-2.5 py-1 rounded-lg bg-zinc-800 hover:bg-zinc-700 text-zinc-300 text-[11px] font-semibold flex items-center gap-1 transition-colors"
              >
                <Plus className="w-3 h-3 text-amber-400" />
                <span>Add Channel</span>
              </button>
            </div>

            {/* Add Channel Inline Form */}
            {showAddChannel && (
              <form onSubmit={handleAddChannel} className="p-3.5 bg-zinc-950 border border-zinc-800 rounded-2xl space-y-3">
                <h4 className="text-xs font-bold text-amber-400">Configure New Channel Target</h4>
                <div>
                  <label className="block text-[10px] text-zinc-400 uppercase mb-1">Channel / Profile Name</label>
                  <input
                    type="text"
                    value={newChannelName}
                    onChange={(e) => setNewChannelName(e.target.value)}
                    placeholder="e.g. US Gaming Shorts or Facto Hindi"
                    className="w-full bg-zinc-900 border border-zinc-800 rounded-xl px-3 py-1.5 text-xs text-white focus:outline-none focus:border-amber-500"
                  />
                </div>
                <div className="grid grid-cols-2 gap-2">
                  <div>
                    <label className="block text-[10px] text-zinc-400 uppercase mb-1">Platform</label>
                    <select
                      value={newChannelPlatform}
                      onChange={(e) => setNewChannelPlatform(e.target.value as any)}
                      className="w-full bg-zinc-900 border border-zinc-800 rounded-xl px-2.5 py-1.5 text-xs text-white"
                    >
                      <option value="youtube">YouTube Shorts</option>
                      <option value="instagram">Instagram Reels</option>
                    </select>
                  </div>
                  <div>
                    <label className="block text-[10px] text-zinc-400 uppercase mb-1">Target Audience</label>
                    <select
                      value={newChannelAudience}
                      onChange={(e) => setNewChannelAudience(e.target.value)}
                      className="w-full bg-zinc-900 border border-zinc-800 rounded-xl px-2.5 py-1.5 text-xs text-white"
                    >
                      <option value="US">American / US</option>
                      <option value="IN">Indian / Hindi</option>
                      <option value="Global">Global</option>
                    </select>
                  </div>
                </div>
                <div className="flex justify-end gap-2 pt-1">
                  <button
                    type="button"
                    onClick={() => setShowAddChannel(false)}
                    className="px-3 py-1.5 text-[11px] text-zinc-400 hover:text-white"
                  >
                    Cancel
                  </button>
                  <button
                    type="submit"
                    className="px-3.5 py-1.5 bg-amber-500 hover:bg-amber-400 text-black font-bold text-[11px] rounded-lg"
                  >
                    Save Channel
                  </button>
                </div>
              </form>
            )}

            {/* Channels List */}
            {channels.length === 0 ? (
              <div className="p-4 text-center text-xs text-zinc-500 bg-zinc-950/40 rounded-2xl border border-dashed border-zinc-800">
                No channels added yet. Defaulting to sandbox/verified mode.
              </div>
            ) : (
              <div className="space-y-2">
                {channels.map((ch) => (
                  <div
                    key={ch.id}
                    className="flex items-center justify-between p-2.5 bg-zinc-950 border border-zinc-800/80 rounded-xl"
                  >
                    <div className="flex items-center gap-2.5">
                      {ch.platform === 'youtube' ? (
                        <YoutubeIcon className="w-4 h-4 text-rose-500" />
                      ) : (
                        <InstagramIcon className="w-4 h-4 text-pink-500" />
                      )}
                      <div>
                        <div className="text-xs font-bold text-white">{ch.name}</div>
                        <div className="text-[10px] text-zinc-400">
                          {ch.niche.toUpperCase()} • {ch.target_audience} Audience
                        </div>
                      </div>
                    </div>
                    <span className="text-[10px] px-2 py-0.5 rounded font-bold uppercase tracking-wider bg-emerald-500/10 text-emerald-400 border border-emerald-500/20">
                      Active
                    </span>
                  </div>
                ))}
              </div>
            )}
          </div>

          {/* Bulk Schedule Configuration */}
          <div className="bg-zinc-900/80 border border-zinc-800 rounded-3xl p-5 space-y-4">
            <div className="text-xs font-bold text-white border-b border-zinc-800 pb-2 flex items-center gap-2">
              <Calendar className="w-4 h-4 text-amber-400" />
              <span>Bulk Scheduling Settings</span>
            </div>

            {/* Platform & Privacy */}
            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="block text-[10px] text-zinc-400 uppercase mb-1">Target Platform</label>
                <select
                  value={targetPlatform}
                  onChange={(e) => setTargetPlatform(e.target.value as any)}
                  className="w-full bg-zinc-950 border border-zinc-800 rounded-xl px-3 py-2 text-xs text-white"
                >
                  <option value="youtube">YouTube Shorts</option>
                  <option value="instagram">Instagram Reels</option>
                </select>
              </div>

              <div>
                <label className="block text-[10px] text-zinc-400 uppercase mb-1">Visibility / Privacy</label>
                <select
                  value={privacy}
                  onChange={(e) => setPrivacy(e.target.value as any)}
                  className="w-full bg-zinc-950 border border-zinc-800 rounded-xl px-3 py-2 text-xs text-white"
                >
                  <option value="unlisted">Unlisted (Bulk Safe Mode)</option>
                  <option value="public">Public (Immediate Blast)</option>
                  <option value="private">Private</option>
                </select>
              </div>
            </div>

            {/* Recurring Time Slot */}
            <div>
              <label className="block text-[10px] text-zinc-400 uppercase mb-1">
                Release Schedule (Daily Time Slot)
              </label>
              <select
                value={timeSlot}
                onChange={(e) => setTimeSlot(e.target.value)}
                className="w-full bg-zinc-950 border border-zinc-800 rounded-xl px-3 py-2 text-xs text-white"
              >
                <option value="daily_10pm">Daily at 10:00 PM (1 video / day)</option>
                <option value="daily_8pm">Daily at 8:00 PM (1 video / day)</option>
                <option value="immediate">Immediate (Post all right away)</option>
                <option value="every_4h">Staggered (Every 4 Hours)</option>
              </select>
            </div>

            {/* Submit Bulk Schedule Button */}
            <button
              onClick={handleBulkSchedule}
              disabled={selectedVideoIds.length === 0}
              className="w-full py-3 rounded-2xl bg-gradient-to-r from-amber-500 via-rose-500 to-violet-600 text-white font-bold text-xs shadow-lg shadow-rose-500/25 hover:opacity-95 transition-all flex items-center justify-center gap-2 disabled:opacity-40"
            >
              <Calendar className="w-4 h-4" />
              <span>Queue {selectedVideoIds.length} Selected Videos for Release</span>
            </button>
          </div>
        </div>

        {/* Right (7 cols): Rendered Video Library & Live Queue */}
        <div className="lg:col-span-7 space-y-6">
          {/* Video Library (Pick for Bulk Upload) */}
          <div className="bg-zinc-900/80 border border-zinc-800 rounded-3xl p-5 space-y-4">
            <div className="flex items-center justify-between border-b border-zinc-800 pb-3">
              <div className="flex items-center gap-2">
                <Layers className="w-4 h-4 text-amber-400" />
                <span className="text-xs font-bold text-white">Ready-to-Post Video Library</span>
                <span className="text-[10px] font-mono px-2 py-0.5 rounded bg-zinc-800 text-zinc-300">
                  {renderedVideos.length} Videos
                </span>
              </div>
              {renderedVideos.length > 0 && (
                <button
                  onClick={handleSelectAllVideos}
                  className="text-[11px] font-semibold text-amber-400 hover:text-amber-300"
                >
                  {selectedVideoIds.length === renderedVideos.length ? 'Deselect All' : 'Select All'}
                </button>
              )}
            </div>

            {renderedVideos.length === 0 ? (
              <div className="p-6 text-center text-xs text-zinc-500 bg-zinc-950/40 rounded-2xl border border-dashed border-zinc-800">
                No rendered videos in library yet. Use the "Viral Shorts & Reels Studio" tab to create your first short!
              </div>
            ) : (
              <div className="max-h-[340px] overflow-y-auto space-y-2 pr-1">
                {renderedVideos.map((vid) => {
                  const isChecked = selectedVideoIds.includes(vid.id);
                  return (
                    <div
                      key={vid.id}
                      onClick={() => handleToggleVideo(vid.id)}
                      className={`flex items-center justify-between p-3 rounded-2xl border cursor-pointer transition-all ${
                        isChecked
                          ? 'bg-amber-500/10 border-amber-500/60 shadow-sm'
                          : 'bg-zinc-950 border-zinc-800/80 hover:bg-zinc-900/80'
                      }`}
                    >
                      <div className="flex items-center gap-3">
                        <input
                          type="checkbox"
                          checked={isChecked}
                          onChange={() => {}}
                          className="w-4 h-4 rounded text-amber-500 bg-zinc-900 border-zinc-700 accent-amber-500 cursor-pointer"
                        />
                        <div>
                          <div className="text-xs font-bold text-white line-clamp-1">{vid.title}</div>
                          <div className="flex items-center gap-2 text-[10px] text-zinc-400 mt-0.5">
                            <span className="uppercase font-bold text-amber-400">
                              {vid.language === 'en' ? '🇺🇸 English' : '🇮🇳 Hindi'}
                            </span>
                            <span>•</span>
                            <span>{Math.round(vid.duration)}s</span>
                            <span>•</span>
                            <span className="text-zinc-500 font-mono">
                              {new Date(vid.created_at).toLocaleDateString()}
                            </span>
                          </div>
                        </div>
                      </div>

                      {vid.hook_text && (
                        <span className="text-[10px] font-bold px-2 py-0.5 rounded bg-rose-500/10 text-rose-400 border border-rose-500/20">
                          {vid.hook_text}
                        </span>
                      )}
                    </div>
                  );
                })}
              </div>
            )}
          </div>

          {/* Active Publishing Queue */}
          <div className="bg-zinc-900/80 border border-zinc-800 rounded-3xl p-5 space-y-4">
            <div className="flex items-center justify-between border-b border-zinc-800 pb-3">
              <div className="flex items-center gap-2 text-xs font-bold text-white">
                <Clock className="w-4 h-4 text-emerald-400" />
                <span>Active Scheduled Publishing Queue</span>
              </div>
              <span className="text-[10px] font-mono px-2 py-0.5 rounded bg-zinc-800 text-zinc-300">
                {queue.length} Tasks
              </span>
            </div>

            {queue.length === 0 ? (
              <div className="p-4 text-center text-xs text-zinc-500 bg-zinc-950/40 rounded-2xl border border-dashed border-zinc-800">
                Publishing queue is currently empty. Queue videos using the panel on the left!
              </div>
            ) : (
              <div className="max-h-[300px] overflow-y-auto space-y-2 pr-1">
                {queue.map((item) => {
                  const isDone = item.status === 'published';
                  const isUploading = item.status === 'uploading';
                  return (
                    <div
                      key={item.id}
                      className="flex items-center justify-between p-3 bg-zinc-950 border border-zinc-800/80 rounded-2xl"
                    >
                      <div className="flex items-center gap-2.5">
                        {item.platform === 'youtube' ? (
                          <YoutubeIcon className="w-4 h-4 text-rose-500" />
                        ) : (
                          <InstagramIcon className="w-4 h-4 text-pink-500" />
                        )}
                        <div>
                          <div className="text-xs font-bold text-white line-clamp-1">
                            {item.video_title || 'Viral Short'}
                          </div>
                          <div className="flex items-center gap-2 text-[10px] text-zinc-400 mt-0.5">
                            <span className="uppercase text-amber-400 font-bold">{item.language}</span>
                            <span>•</span>
                            <span className="capitalize">{item.privacy}</span>
                            <span>•</span>
                            <span className="text-zinc-500">
                              {item.scheduled_time
                                ? `Drop: ${new Date(item.scheduled_time).toLocaleString()}`
                                : 'Immediate Drop'}
                            </span>
                          </div>
                        </div>
                      </div>

                      <div className="flex items-center gap-2">
                        {isDone ? (
                          <span className="text-[10px] px-2 py-0.5 rounded-md font-bold uppercase bg-emerald-500/10 text-emerald-400 border border-emerald-500/20 flex items-center gap-1">
                            <CheckCircle2 className="w-3 h-3" />
                            <span>Done</span>
                          </span>
                        ) : isUploading ? (
                          <span className="text-[10px] px-2 py-0.5 rounded-md font-bold uppercase bg-amber-500/10 text-amber-400 border border-amber-500/20 flex items-center gap-1">
                            <RefreshCw className="w-3 h-3 animate-spin" />
                            <span>Uploading</span>
                          </span>
                        ) : (
                          <button
                            onClick={() => handleRunSingle(item.id)}
                            className="px-2.5 py-1 rounded-lg bg-zinc-800 hover:bg-zinc-700 text-zinc-300 text-[11px] font-semibold transition-colors flex items-center gap-1"
                          >
                            <Play className="w-3 h-3 fill-current text-emerald-400" />
                            <span>Post Now</span>
                          </button>
                        )}

                        {item.external_url && (
                          <a
                            href={item.external_url}
                            target="_blank"
                            rel="noopener noreferrer"
                            className="p-1 text-zinc-400 hover:text-white"
                          >
                            <ExternalLink className="w-3.5 h-3.5" />
                          </a>
                        )}
                      </div>
                    </div>
                  );
                })}
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
