'use client';

import React from 'react';
import { Film, Zap, Send, TrendingUp, Sparkles } from 'lucide-react';

export type StudioTab = 'clipping' | 'shorts_creator' | 'publisher' | 'analytics';

interface StudioNavbarProps {
  activeTab: StudioTab;
  onTabChange: (tab: StudioTab) => void;
}

export function StudioNavbar({ activeTab, onTabChange }: StudioNavbarProps) {
  const tabs: { id: StudioTab; label: string; icon: any; badge?: string }[] = [
    {
      id: 'clipping',
      label: 'Video Clipping Studio',
      icon: Film,
      badge: 'Podcast/Vlog'
    },
    {
      id: 'shorts_creator',
      label: 'Viral Shorts & Reels Studio',
      icon: Zap,
      badge: 'Facto/Story'
    },
    {
      id: 'publisher',
      label: 'Bulk Publisher & Scheduler',
      icon: Send,
      badge: 'YT & IG'
    },
    {
      id: 'analytics',
      label: 'Self-Improving Analytics',
      icon: TrendingUp
    }
  ];

  return (
    <div className="w-full bg-zinc-950/80 backdrop-blur-md border-b border-zinc-800/80 sticky top-0 z-40 px-4 py-3">
      <div className="max-w-7xl mx-auto flex flex-col md:flex-row items-center justify-between gap-4">
        {/* Brand & Tagline */}
        <div className="flex items-center gap-3">
          <div className="w-10 h-10 rounded-xl bg-gradient-to-tr from-amber-500 via-rose-500 to-violet-600 flex items-center justify-center shadow-lg shadow-rose-500/20">
            <Sparkles className="w-5 h-5 text-white" />
          </div>
          <div>
            <div className="flex items-center gap-2">
              <h1 className="text-lg font-bold tracking-tight text-white">Clipping & Shorts Studio</h1>
              <span className="text-[10px] uppercase font-bold tracking-wider px-2 py-0.5 rounded-full bg-gradient-to-r from-amber-500/20 to-rose-500/20 text-amber-400 border border-amber-500/30">
                v3.0 Multi-Channel
              </span>
            </div>
            <p className="text-xs text-zinc-400">Autonomous Viral Shorts, Dual-Language Voiceover & Bulk Publisher</p>
          </div>
        </div>

        {/* Mode Navigation Tabs */}
        <div className="flex items-center gap-1.5 p-1 bg-zinc-900/90 rounded-2xl border border-zinc-800/80">
          {tabs.map((tab) => {
            const Icon = tab.icon;
            const isActive = activeTab === tab.id;
            return (
              <button
                key={tab.id}
                onClick={() => onTabChange(tab.id)}
                className={`flex items-center gap-2 px-3.5 py-2 rounded-xl text-xs font-semibold transition-all duration-200 ${
                  isActive
                    ? 'bg-gradient-to-r from-amber-500 to-rose-500 text-white shadow-md shadow-rose-500/25'
                    : 'text-zinc-400 hover:text-zinc-200 hover:bg-zinc-800/50'
                }`}
              >
                <Icon className={`w-3.5 h-3.5 ${isActive ? 'text-white' : 'text-zinc-400'}`} />
                <span>{tab.label}</span>
                {tab.badge && (
                  <span
                    className={`text-[9px] px-1.5 py-0.5 rounded-md font-bold uppercase tracking-wider ${
                      isActive ? 'bg-black/30 text-white' : 'bg-zinc-800 text-zinc-400'
                    }`}
                  >
                    {tab.badge}
                  </span>
                )}
              </button>
            );
          })}
        </div>
      </div>
    </div>
  );
}
