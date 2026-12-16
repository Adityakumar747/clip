'use client';

import React from 'react';
import { Film, Zap, Send, TrendingUp, Sparkles } from 'lucide-react';

export type StudioTab = 'clipping' | 'shorts_creator' | 'publisher' | 'analytics';

interface StudioNavbarProps {
  activeTab: StudioTab;
  onTabChange: (tab: StudioTab) => void;
  lightTheme?: boolean;
}

export function StudioNavbar({ activeTab, onTabChange, lightTheme = false }: StudioNavbarProps) {
  const tabs: { id: StudioTab; label: string; icon: any; badge?: string }[] = [
    {
      id: 'clipping',
      label: 'Clipper',
      icon: Film,
    },
    {
      id: 'shorts_creator',
      label: 'Shorts Studio',
      icon: Zap,
    },
    {
      id: 'publisher',
      label: 'Publisher',
      icon: Send,
    },
    {
      id: 'analytics',
      label: 'Analytics',
      icon: TrendingUp,
    },
  ];

  return (
    <div className="w-full bg-[#FAF9F6]/90 backdrop-blur-xl border-b border-black/8 sticky top-0 z-40 px-4 py-3">
      <div className="max-w-7xl mx-auto flex flex-col md:flex-row items-center justify-between gap-3">
        {/* Brand & Tagline */}
        <div className="flex items-center gap-3">
          <div className="w-9 h-9 rounded-xl bg-[#18181B] flex items-center justify-center shadow-sm">
            <Sparkles className="w-4 h-4 text-amber-300" />
          </div>
          <div>
            <div className="flex items-center gap-2">
              <h1 className="text-base font-extrabold tracking-tight text-[#18181B]">
                clip<span className="italic font-semibold text-stone-600">studio</span>
              </h1>
              <span className="text-[10px] uppercase font-bold tracking-wider px-2 py-0.5 rounded-full bg-stone-200/80 text-stone-700">
                7-Layer Studio
              </span>
            </div>
            <p className="text-[11px] text-stone-500">
              Hinglish Clipper · Remotion Timeline · Auto Publisher
            </p>
          </div>
        </div>

        {/* Clean Floating Pill Mode Navigation */}
        <div className="flex flex-wrap items-center justify-center gap-1 p-1 rounded-full border bg-white border-black/10 shadow-sm">
          {tabs.map((tab) => {
            const Icon = tab.icon;
            const isActive = activeTab === tab.id;
            return (
              <button
                key={tab.id}
                onClick={() => onTabChange(tab.id)}
                className={`flex items-center gap-1.5 px-3.5 py-1.5 rounded-full text-xs font-semibold transition-all duration-200 ${
                  isActive
                    ? 'bg-[#18181B] text-white shadow-sm'
                    : 'text-stone-600 hover:text-[#18181B] hover:bg-stone-100'
                }`}
              >
                <Icon className={`w-3.5 h-3.5 ${isActive ? 'text-amber-300' : 'text-stone-500'}`} />
                <span>{tab.label}</span>
                {tab.badge && (
                  <span
                    className={`hidden sm:inline text-[9px] px-1.5 py-0.5 rounded-full font-bold uppercase tracking-wider ${
                      isActive ? 'bg-white/15 text-white' : 'bg-stone-100 text-stone-500'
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
