'use client';

import React, { useState, useEffect } from 'react';
import Connections from '@/components/Connections';
import JobForm from '@/components/JobForm';
import Projects from '@/components/Projects';
import ProjectTools from '@/components/ProjectTools';
import Image from 'next/image';
import JobProgress from '@/components/JobProgress';
import ClipStudio from '@/components/ClipStudio';
import PreRenderReview from '@/components/PreRenderReview';
import type { StudioTab } from '@/components/StudioNavbar';
import { ShortsCreatorForm } from '@/components/ShortsCreator/ShortsCreatorForm';
import { StoryReviewModal } from '@/components/ShortsCreator/StoryReviewModal';
import { ShortsPreview } from '@/components/ShortsCreator/ShortsPreview';
import { PublisherHub } from '@/components/Publisher/PublisherHub';
import { FeedbackTracker } from '@/components/Analytics/FeedbackTracker';
import { SendToPublisherModal } from '@/components/ResultsGallery';

import { submitClippingJob, fetchJobStatus, cancelJob } from '@/lib/api';
import { API_BASE_URL, JobParams, JobStatusResponse } from '@/lib/constants';
import { GeneratedScriptResponse, RenderedShortResult } from '@/lib/shortsApi';
import { Sun, Moon } from 'lucide-react';

export default function Home() {
  const [offlinePreview,setOfflinePreview]=useState(false);
  useEffect(()=>{
    const request=new AbortController();
    fetch(API_BASE_URL+'/api/publisher/scheduler-status',{signal:request.signal,cache:'no-store'})
      .then(res=>setOfflinePreview(res.status===404)).catch(()=>{});
    return ()=>request.abort();
  },[]);
  // Studio navigation tab
  const [activeTab, setActiveTab] = useState<StudioTab | "projects" | "connections">('clipping');

  const [theme,setTheme]=useState<'dark'|'light'>('dark');
  const tabs=[
    ['clipping','Create'],['projects','Projects'],['shorts_creator','Narrate'],['publisher','Publish'],['analytics','Analytics'],['connections','AI Connections']
  ] as const;
  const [jobId, setJobId] = useState<string | null>(null);
  const [jobData, setJobData] = useState<JobStatusResponse | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [viewMode, setViewMode] = useState<'progress' | 'studio'>('progress');
  const [pollTrigger, setPollTrigger] = useState(0);
  const [publisherModalJobId, setPublisherModalJobId] = useState<string | null>(null);

  // Shorts Creator states
  const [generatedScriptData, setGeneratedScriptData] = useState<GeneratedScriptResponse | null>(null);
  const [isReviewModalOpen, setIsReviewModalOpen] = useState(false);
  const [renderedResults, setRenderedResults] = useState<RenderedShortResult[]>([]);

  useEffect(()=>{
    function restore(){
      const project = new URLSearchParams(location.search).get('project');
      setJobId(project && /^[a-f0-9]{8}$/.test(project)?project:null);
      setJobData(null);
      setViewMode('progress');
      setActiveTab('clipping');
      setErrorMsg(null);
    }
    queueMicrotask(()=>{
      restore();
      try {if(localStorage.getItem('clipstudio.theme')==='light')setTheme('light');} catch {}
    });
    window.addEventListener('popstate',restore);
    return ()=>window.removeEventListener('popstate',restore);
  },[]);
  function switchTheme(){
    const next=theme==='dark'?'light':'dark';
    setTheme(next);
    try {localStorage.setItem('clipstudio.theme',next);}catch{}
  }
  function openProject(id:string|null){
    if(id!==jobId) window.history.pushState(null,'',id?'?project='+id:location.pathname);
    setJobId(id);
    setJobData(null);
    setPublisherModalJobId(null);
    setErrorMsg(null);
    setViewMode('progress');
    setActiveTab('clipping');
    setPollTrigger(n=>n+1);
  }
  // Event listeners for publisher integration
  useEffect(() => {
    const handleOpenPublisher = (event: Event) => {
      const id = (event as CustomEvent<{job_id?:string}>).detail?.job_id;
      if (id && offlinePreview) setActiveTab('publisher');
      else if (id) setPublisherModalJobId(id);
    };
    const handleSwitchTab = (event: Event) => {
      if ((event as CustomEvent<{tab?:string}>).detail?.tab==='publisher') setActiveTab('publisher');
    };
    window.addEventListener('open-send-to-publisher', handleOpenPublisher);
    window.addEventListener('switch-to-publisher-tab', handleSwitchTab);
    return () => {
      window.removeEventListener('open-send-to-publisher', handleOpenPublisher);
      window.removeEventListener('switch-to-publisher-tab', handleSwitchTab);
    };
  }, [offlinePreview]);

  React.useEffect(() => {
    if (!jobId) return;

    let isMounted = true;
    let timer:ReturnType<typeof setTimeout>;
    const fetchStatus = async () => {
      try {
        const data = await fetchJobStatus(jobId);
        if (!isMounted) return;
        setErrorMsg(null);
        setJobData(data);
        if (data.status === 'done') {
          setViewMode('studio');
          return true;
        } else if (data.status === 'awaiting_review' || data.status === 'error' || data.status === 'cancelled') {
          return true;
        }
        return false;
      } catch {
        if(isMounted)setErrorMsg('Could not load this project. Retrying…');
        return false;
      }
    };

    const poll=async()=>{
      const done=await fetchStatus();
      if(!done&&isMounted)timer=setTimeout(poll,1800);
    };
    void poll();

    return () => {
      isMounted = false;
      clearTimeout(timer);
    };
  }, [jobId, pollTrigger]);

  const handleClippingSubmit = async (params: JobParams) => {
    setIsSubmitting(true);
    setErrorMsg(null);
    setViewMode('progress');
    try {
      const id = await submitClippingJob(params);
      openProject(id);
      setJobData({
        job_id: id,
        status: 'pending',
        progress: 'Job submitted to server...',
        requested_count: params.clip_count,
        actual_count: 0,
        clips: [],
      });
      return true;
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : 'Failed to submit job');
      return false;
    } finally {
      setIsSubmitting(false);
    }
  };

  const handleClippingReset = () => {
    openProject(null);
  };

  const handleCancelAndReset = async () => {
    if (jobId) {
      try {
        await cancelJob(jobId);
      } catch (err) {
        console.warn('Cancel request failed:', err);
      }
    }
    handleClippingReset();
  };

  // Shorts Creator handlers
  const handleScriptGenerated = (data: GeneratedScriptResponse) => {
    setGeneratedScriptData(data);
    setIsReviewModalOpen(true);
  };

  const handleRenderComplete = (results: RenderedShortResult[]) => {
    setRenderedResults(results);
    setIsReviewModalOpen(false);
  };

  return (
    <main className="clip-app pb-16" data-theme={theme}>
      <header className="cs"><div className="cs-top">
        <button className="cs-logo" onClick={()=>openProject(null)}><Image alt="" src="/piku.svg" width={40} height={36}/>ClipStudio</button>
        <nav aria-label="Workspace" className="cs-flex cs-nav">
          {tabs.map(([tab,label])=><button key={tab} aria-pressed={activeTab===tab} onClick={()=>setActiveTab(tab)}>
            {tab==='clipping' && jobId?(jobData?.status==='awaiting_review'?'Moments':jobData?.status==='done'?'Edit & export':'Studio'):label}
          </button>)}
        </nav>
        <button aria-label={'Switch to '+(theme==='dark'?'light':'dark')+' theme'} onClick={switchTheme}>{theme==='dark'?<Sun size={18}/>:<Moon size={18}/>}</button>
      </div></header>
      <div className={activeTab==='clipping'&&!jobId?'creator-container':'max-w-7xl mx-auto px-4 sm:px-6 pt-5'}>
        {!offlinePreview && activeTab==='connections' && <Connections/>}
        {activeTab==='projects' && <Projects open={openProject}/>}
        {activeTab==='clipping' && jobId && <div className="cs flex justify-between items-center">
          <button className="cs-quiet" onClick={()=>setActiveTab('projects')}>← Projects</button>
          <button className="cs-quiet" onClick={()=>openProject(null)}>+ New project</button>
        </div>}
        {activeTab==='clipping' && jobId && !jobData && <p className="text-center">Opening project…</p>}
        {/* Direct Send to Publisher Modal from ClipStudio or global event */}
        {publisherModalJobId && jobData && jobData.job_id === publisherModalJobId && (
          <SendToPublisherModal
            jobData={jobData}
            onClose={() => setPublisherModalJobId(null)}
          />
        )}
        {/* TAB 1: AI VIDEO CLIPPING STUDIO */}
        {activeTab === 'clipping' && (
          <div className="space-y-8">
            {errorMsg && (
              <div className="max-w-3xl mx-auto mb-8 bg-red-950/50 border border-red-800 text-red-200 p-4 rounded-2xl text-sm text-center">
                {errorMsg}
              </div>
            )}

            {!jobId && (
              <div className="pt-2">
                <JobForm onSubmit={handleClippingSubmit} isLoading={isSubmitting} />
              </div>
            )}

            {jobId && jobData && jobData.status === 'awaiting_review' && (
              <PreRenderReview
                jobData={jobData}
                onRenderStarted={() => {
                  setViewMode('progress');
                  setPollTrigger((prev) => prev + 1);
                }}
                onCancel={handleCancelAndReset}
              />
            )}

            {jobId && jobData && jobData.status !== 'awaiting_review' && viewMode === 'progress' && (
              <JobProgress
                jobData={jobData}
                onOpenStudio={() => setViewMode('studio')}
                onResumeJob={() => setPollTrigger((prev) => prev + 1)}
                onCancelAndReset={handleCancelAndReset}
              />
            )}

            {jobId && jobData?.status==='done' && <ProjectTools key={jobId} data={jobData}/>}
            {jobId && jobData && jobData.status !== 'awaiting_review' && (viewMode === 'studio' || jobData.status === 'done') && (
              <ClipStudio
                jobData={jobData}
                onReset={handleClippingReset}
                onJobRefresh={setJobData}
                onViewProgress={jobData.status !== 'done' ? () => setViewMode('progress') : undefined}
              />
            )}
          </div>
        )}

        {offlinePreview && activeTab!=='projects' && activeTab!=='clipping' && <section className="cs">
          <div className="cs-wrap cs-tools">
            <h2>Editing preview</h2>
            <p>This isolated preview includes clipping, editing, exports and team review. Run the full studio to access narration, publishing and analytics.</p>
            <code className="cs-card">python run_studio.py</code>
            <button onClick={()=>setActiveTab('clipping')}>Return to the editor</button>
          </div>
        </section>}
        {!offlinePreview && activeTab === 'shorts_creator' && (
          <div className="space-y-8 cs-themed">
            {renderedResults.length > 0 ? (
              <ShortsPreview
                results={renderedResults}
                onReset={() => {
                  setRenderedResults([]);
                  setGeneratedScriptData(null);
                }}
                onGoToPublisher={() => setActiveTab('publisher')}
              />
            ) : (
              <ShortsCreatorForm onScriptGenerated={handleScriptGenerated} />
            )}

            {/* Modal for Reviewing Storyline & Customizing Editing */}
            {isReviewModalOpen && generatedScriptData && (
              <StoryReviewModal
                scriptData={generatedScriptData}
                onClose={() => setIsReviewModalOpen(false)}
                onRenderComplete={handleRenderComplete}
              />
            )}
          </div>
        )}

        {/* TAB 3: BULK PUBLISHER & SCHEDULER */}
        {!offlinePreview && activeTab === 'publisher' && <PublisherHub />}

        {/* TAB 4: SELF-IMPROVING ANALYTICS */}
        {!offlinePreview && activeTab === 'analytics' && <FeedbackTracker />}
      </div>
    </main>
  );
}
