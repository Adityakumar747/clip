'use client';

import React from 'react';
import { JobStatusResponse } from '@/lib/constants';
import { Loader2, AlertTriangle, CheckCircle2, Download, ShieldCheck } from 'lucide-react';

interface Props {
  jobData: JobStatusResponse;
}

export default function JobProgress({ jobData }: Props) {
  const steps = [
    { id: 'downloading', label: 'Downloading' },
    { id: 'transcribing', label: 'Transcribing' },
    { id: 'selecting_clips', label: 'Finding Best Moments' },
    { id: 'rendering', label: 'Rendering Clips' },
    { id: 'done', label: 'Complete' },
  ];

  const getStepIndex = (status: string) => {
    return steps.findIndex((s) => s.id === status);
  };

  const currentIndex = getStepIndex(jobData.status);

  return (
    <div className="max-w-3xl mx-auto space-y-8 bg-zinc-900 border border-zinc-800 rounded-3xl p-8 shadow-2xl">
      {/* Header */}
      <div className="text-center space-y-2">
        <h2 className="text-2xl font-black tracking-tight text-zinc-100">
          Processing Video & Crafting Clips
        </h2>
        <p className="text-sm text-zinc-400">Job ID: <span className="font-mono text-purple-400">{jobData.job_id}</span></p>
      </div>

      {/* Pipeline Progress Step Indicator */}
      <div className="grid grid-cols-5 gap-2">
        {steps.map((step, idx) => {
          const isDone = currentIndex > idx || jobData.status === 'done';
          const isCurrent = currentIndex === idx;
          return (
            <div key={step.id} className="flex flex-col items-center space-y-2">
              <div
                className={`w-10 h-10 rounded-full flex items-center justify-center font-bold text-xs transition-all ${
                  isDone
                    ? 'bg-purple-600 text-white'
                    : isCurrent
                    ? 'bg-purple-500/20 text-purple-300 border-2 border-purple-500 animate-pulse'
                    : 'bg-zinc-800 text-zinc-500'
                }`}
              >
                {isDone ? <CheckCircle2 className="w-5 h-5" /> : idx + 1}
              </div>
              <span
                className={`text-[11px] font-medium text-center ${
                  isCurrent ? 'text-purple-300 font-bold' : isDone ? 'text-zinc-300' : 'text-zinc-600'
                }`}
              >
                {step.label}
              </span>
            </div>
          );
        })}
      </div>

      {/* Live Status Output Box */}
      <div className="bg-zinc-950 border border-zinc-800/80 rounded-2xl p-6 flex items-center gap-4">
        {jobData.status !== 'done' && jobData.status !== 'error' ? (
          <Loader2 className="w-6 h-6 text-purple-500 animate-spin shrink-0" />
        ) : jobData.status === 'done' ? (
          <CheckCircle2 className="w-6 h-6 text-emerald-500 shrink-0" />
        ) : (
          <AlertTriangle className="w-6 h-6 text-red-500 shrink-0" />
        )}
        <div className="flex-1 min-w-0">
          <div className="text-sm font-semibold text-zinc-200">{jobData.progress}</div>
          <div className="text-xs text-zinc-500 mt-0.5">Please wait, AI model is processing video frame by frame...</div>
        </div>
      </div>

      {/* Quality Enforcement Transparency Notice */}
      {jobData.notice && (
        <div className="bg-amber-950/40 border border-amber-800/50 rounded-2xl p-5 flex items-start gap-4">
          <ShieldCheck className="w-6 h-6 text-amber-400 shrink-0 mt-0.5" />
          <div className="space-y-1 text-sm text-amber-200">
            <h4 className="font-bold text-amber-300">Quality Filtering Applied</h4>
            <p className="text-xs leading-relaxed text-amber-200/90">{jobData.notice}</p>
          </div>
        </div>
      )}

      {/* Error state */}
      {jobData.status === 'error' && (
        <div className="bg-red-950/40 border border-red-800/50 rounded-2xl p-5 text-red-200 text-sm">
          <p className="font-bold text-red-300">Execution Error</p>
          <p className="text-xs mt-1 text-red-300/80 font-mono">{jobData.error}</p>
        </div>
      )}
    </div>
  );
}
