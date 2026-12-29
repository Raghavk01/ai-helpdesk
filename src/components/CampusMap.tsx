import React, { useState, useMemo } from 'react';
import { CAMPUS_BUILDINGS, ALL_BLOCKS, CAMPUS_PHOTOS } from '../data/mockData';
import { CampusBuilding, CampusPhoto } from '../types';
import { ChevronLeft, ChevronRight, Images } from 'lucide-react';

function getPhotosForBlock(blockLetter: string): CampusPhoto[] {
  const target = blockLetter.replace(/^Block\s+/i, '').trim().toUpperCase();
  const seen = new Set<string>();
  const matches: CampusPhoto[] = [];

  for (const photo of CAMPUS_PHOTOS) {
    const raw = (photo.block || '').trim();
    const isExact = raw.toUpperCase() === blockLetter.toUpperCase();
    const rangeMatch = raw.match(/^Blocks\s+([A-Z])\s*[–-]\s*([A-Z])$/i);
    let inRange = false;
    if (rangeMatch && target.length === 1) {
      const start = rangeMatch[1].toUpperCase().charCodeAt(0);
      const end = rangeMatch[2].toUpperCase().charCodeAt(0);
      const code = target.charCodeAt(0);
      inRange = code >= Math.min(start, end) && code <= Math.max(start, end);
    }

    if ((isExact || inRange) && !seen.has(photo.id)) {
      seen.add(photo.id);
      matches.push(photo);
    }
  }

  return matches;
}

export const CampusMap: React.FC = () => {
  const [selectedBuilding, setSelectedBuilding] = useState<CampusBuilding>(CAMPUS_BUILDINGS[0]);
  const [activePhotoIdx, setActivePhotoIdx] = useState<number>(0);
  const [showDirections, setShowDirections] = useState(false);

  const selectBuilding = (bldg: CampusBuilding) => {
    setSelectedBuilding(bldg);
    setActivePhotoIdx(0);
    setShowDirections(false);
  };

  const blockPhotos = useMemo(
    () => getPhotosForBlock(selectedBuilding.blockLetter),
    [selectedBuilding.blockLetter]
  );

  const photoCounts = useMemo(() => {
    const map: Record<string, number> = {};
    for (const b of CAMPUS_BUILDINGS) {
      map[b.blockLetter] = getPhotosForBlock(b.blockLetter).length;
    }
    return map;
  }, []);

  const safeIdx = blockPhotos.length > 0 ? Math.min(activePhotoIdx, blockPhotos.length - 1) : 0;
  const activePhoto = blockPhotos[safeIdx] || null;

  return (
    <div className="w-full">
      {/* Editorial Hero */}
      <div className="py-16 sm:py-20 px-6 sm:px-10 text-center border-b border-[rgba(26,26,26,0.08)] bg-[#fdfcf9]">
        <span className="font-mono-space text-[#c43a3a] tracking-[0.16em] block mb-2 font-bold text-xs">
          Manav Rachna University · Sector 43, Aravalli Hills
        </span>
        <h1 className="font-serif-cormorant text-4xl sm:text-6xl md:text-[4.5rem] font-light tracking-tight text-[#1a1a1a] leading-tight my-4 italic">
          Campus Blocks &amp; Photo Guide
        </h1>
        <p className="text-sm sm:text-lg text-[rgba(26,26,26,0.6)] max-w-2xl mx-auto leading-relaxed">
          Explore the {CAMPUS_BUILDINGS.length} verified campus blocks (Blocks A–Q). Select any block below to view all archived photos and floor directories.
        </p>
      </div>

      <div className="max-w-[1360px] mx-auto px-6 sm:px-10 py-12 sm:py-16 space-y-10">
        {/* Quick Block Selector Strip */}
        <div className="space-y-3 pb-3 border-b border-[rgba(26,26,26,0.08)]">
          <div className="flex items-center justify-between">
            <span className="font-mono-space text-[0.65rem] text-[rgba(26,26,26,0.5)] uppercase tracking-wider">
              Select a Block to View Pictures:
            </span>
            <span className="font-mono-space text-[0.65rem] text-[#c43a3a] font-bold">
              {selectedBuilding.blockLetter} · {blockPhotos.length} photo{blockPhotos.length === 1 ? '' : 's'}
            </span>
          </div>

          <div className="flex items-center gap-1.5 overflow-x-auto pb-2 no-scrollbar">
            {ALL_BLOCKS.map((blk) => {
              const count = photoCounts[blk] || 0;
              const isSelected = selectedBuilding.blockLetter === blk;
              return (
                <button
                  key={blk}
                  onClick={() => {
                    const found = CAMPUS_BUILDINGS.find((b) => b.blockLetter === blk);
                    if (found) selectBuilding(found);
                  }}
                  title={count > 0 ? `${blk} (${count} photo${count > 1 ? 's' : ''})` : `${blk} (no photos archived yet)`}
                  className={`px-3 py-1 text-xs font-mono-space transition-colors whitespace-nowrap cursor-pointer border ${
                    isSelected
                      ? 'bg-[#c43a3a] text-white border-[#c43a3a] font-bold'
                      : 'bg-white text-[rgba(26,26,26,0.65)] border-[rgba(26,26,26,0.12)] hover:border-[#1a1a1a]'
                  }`}
                >
                  {blk.replace('Block ', '')}
                  {count > 0 && <span className="ml-1 opacity-65 text-[10px]">·{count}</span>}
                </button>
              );
            })}
          </div>
        </div>

        {/* 2-Column: Large Block Photo Gallery + Block Details Inspector */}
        <div className="grid grid-cols-1 lg:grid-cols-[1.65fr_1fr] gap-12 sm:gap-14 items-start">
          <div className="space-y-6">
            {/* Main Photo Viewer (replaces the cluttered floating-pin map) */}
            {activePhoto ? (
              <div className="space-y-3">
                <div className="relative bg-[#111111] aspect-[16/10] overflow-hidden border border-[#1a1a1a]">
                  <img
                    src={activePhoto.url}
                    alt={activePhoto.title}
                    className="w-full h-full object-cover"
                  />
                  <span className="absolute top-3 left-3 bg-[#1a1a1a]/90 text-white font-mono-space px-3 py-1 text-xs font-bold border border-white/20">
                    {selectedBuilding.blockLetter}
                  </span>
                  <span className="absolute top-3 right-3 bg-[#1a1a1a]/90 text-white font-mono-space px-2.5 py-1 text-[11px] border border-white/20">
                    {safeIdx + 1} / {blockPhotos.length}
                  </span>

                  {blockPhotos.length > 1 && (
                    <>
                      <button
                        type="button"
                        aria-label="Previous photo"
                        onClick={() =>
                          setActivePhotoIdx((safeIdx - 1 + blockPhotos.length) % blockPhotos.length)
                        }
                        className="absolute left-3 top-1/2 -translate-y-1/2 bg-[#1a1a1a]/85 hover:bg-[#c43a3a] text-white p-2 transition-colors cursor-pointer"
                      >
                        <ChevronLeft className="w-5 h-5" />
                      </button>
                      <button
                        type="button"
                        aria-label="Next photo"
                        onClick={() => setActivePhotoIdx((safeIdx + 1) % blockPhotos.length)}
                        className="absolute right-3 top-1/2 -translate-y-1/2 bg-[#1a1a1a]/85 hover:bg-[#c43a3a] text-white p-2 transition-colors cursor-pointer"
                      >
                        <ChevronRight className="w-5 h-5" />
                      </button>
                    </>
                  )}
                </div>

                {/* Caption bar */}
                <div className="bg-white border border-[rgba(26,26,26,0.12)] px-4 py-3 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2">
                  <div>
                    <h2 className="font-serif-cormorant text-xl font-semibold text-[#1a1a1a] leading-snug">
                      {activePhoto.title}
                    </h2>
                    <div className="font-mono-space text-[11px] text-[rgba(26,26,26,0.55)] mt-0.5">
                      {activePhoto.location}
                    </div>
                  </div>
                  <span className="font-mono-space text-[10px] uppercase tracking-wider text-[#c43a3a] font-bold whitespace-nowrap">
                    {activePhoto.category}
                  </span>
                </div>

                {/* Thumbnail strip of all pictures for this block */}
                {blockPhotos.length > 1 && (
                  <div className="space-y-2">
                    <span className="font-mono-space text-[10px] uppercase tracking-wider text-[rgba(26,26,26,0.5)] block">
                      All Photos of {selectedBuilding.blockLetter} ({blockPhotos.length})
                    </span>
                    <div className="grid grid-cols-3 sm:grid-cols-4 gap-2.5">
                      {blockPhotos.map((photo, idx) => (
                        <button
                          key={photo.id}
                          type="button"
                          onClick={() => setActivePhotoIdx(idx)}
                          title={photo.title}
                          className={`group text-left overflow-hidden border transition-all cursor-pointer bg-white ${
                            idx === safeIdx
                              ? 'border-[#c43a3a] ring-2 ring-[#c43a3a]'
                              : 'border-[rgba(26,26,26,0.12)] opacity-80 hover:opacity-100 hover:border-[#1a1a1a]'
                          }`}
                        >
                          <div className="aspect-[16/10] overflow-hidden bg-[#111]">
                            <img
                              src={photo.url}
                              alt={photo.title}
                              className="w-full h-full object-cover"
                            />
                          </div>
                          <div className="px-2 py-1.5 text-[10px] font-mono-space text-[#1a1a1a] truncate">
                            {photo.title}
                          </div>
                        </button>
                      ))}
                    </div>
                  </div>
                )}
              </div>
            ) : (
              <div className="aspect-[16/10] bg-[#111111] text-[#fdfcf9] border border-[#1a1a1a] flex flex-col items-center justify-center text-center px-8">
                <span className="font-mono-space text-xs font-bold uppercase tracking-[0.18em] text-[#f87171]">
                  {selectedBuilding.blockLetter}
                </span>
                <p className="font-serif-cormorant text-2xl sm:text-3xl font-light mt-2">
                  Photo Coming Soon
                </p>
                <p className="text-xs text-white/70 mt-2 max-w-md leading-relaxed">
                  A verified campus photograph for {selectedBuilding.blockLetter} has not been archived yet. Select another block below to browse its pictures.
                </p>
              </div>
            )}

            {/* Block Selector Grid Below */}
            <div className="space-y-3 pt-2">
              <span className="font-mono-space text-[0.65rem] text-[rgba(26,26,26,0.5)] uppercase tracking-wider block">
                All Verified Campus Blocks ({CAMPUS_BUILDINGS.length})
              </span>
              <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-4 gap-2.5">
                {CAMPUS_BUILDINGS.map((b) => {
                  const count = photoCounts[b.blockLetter] || 0;
                  return (
                    <button
                      key={b.id}
                      onClick={() => selectBuilding(b)}
                      className={`p-3 text-left border transition-all text-xs cursor-pointer ${
                        selectedBuilding.id === b.id
                          ? 'bg-white border-[#c43a3a] ring-1 ring-[#c43a3a] shadow-xs'
                          : 'bg-white border-[rgba(26,26,26,0.1)] text-[#666] hover:border-[#1a1a1a]'
                      }`}
                    >
                      <div className="flex items-center justify-between gap-1">
                        <span className="font-mono-space text-[#c43a3a] font-bold">{b.blockLetter}</span>
                        {count > 0 && (
                          <span className="font-mono-space text-[10px] text-[rgba(26,26,26,0.55)] inline-flex items-center gap-0.5">
                            <Images className="w-2.5 h-2.5" />
                            {count}
                          </span>
                        )}
                      </div>
                      <div className="font-serif-cormorant text-sm font-semibold text-[#1a1a1a] line-clamp-1 mt-0.5">
                        {b.name.split(':')[1]?.trim() || b.name}
                      </div>
                    </button>
                  );
                })}
              </div>
            </div>
          </div>

          {/* Right Details Panel */}
          <div className="border border-[rgba(26,26,26,0.12)] bg-white p-6 space-y-6">
            <div>
              <span className="font-mono-space text-[#c43a3a] block mb-1">
                {selectedBuilding.category} Facility
              </span>
              <h3 className="font-serif-cormorant text-2xl font-semibold text-[#1a1a1a] leading-tight">
                {selectedBuilding.name}
              </h3>
              <p className="text-xs text-[rgba(26,26,26,0.65)] mt-2.5 leading-relaxed">
                {selectedBuilding.description}
              </p>
            </div>

            <div className="py-3 border-y border-[rgba(26,26,26,0.08)] text-xs font-mono-space text-[#555]">
              <span className="font-bold text-[#1a1a1a] block mb-1">Access Hours:</span>
              <span>{selectedBuilding.hours}</span>
            </div>

            {/* Floor Directory */}
            <div className="space-y-3">
              <span className="font-mono-space text-[0.65rem] text-[rgba(26,26,26,0.5)] uppercase tracking-wider block">
                Floor Directory
              </span>
              <div className="space-y-2">
                {selectedBuilding.floors.map((fl, fIdx) => (
                  <div key={fIdx} className="p-3 bg-[#fdfcf9] border border-[rgba(26,26,26,0.06)] text-xs">
                    <div className="font-mono-space font-bold text-[#1a1a1a] mb-1">{fl.floor}</div>
                    <div className="text-[rgba(26,26,26,0.6)] space-y-0.5">
                      {fl.departments.map((dept, dIdx) => (
                        <div key={dIdx}>· {dept}</div>
                      ))}
                    </div>
                  </div>
                ))}
              </div>
            </div>

            <div>
              <button
                onClick={() => setShowDirections(!showDirections)}
                className="w-full py-2.5 bg-[#1a1a1a] text-white font-mono-space uppercase tracking-wider text-xs hover:bg-black transition-colors cursor-pointer"
              >
                {showDirections ? 'Hide Walking Route' : `Navigate to ${selectedBuilding.blockLetter}`}
              </button>

              {showDirections && (
                <div className="mt-3 p-3.5 border border-[#c43a3a]/30 bg-[#fffdfd] text-xs text-[#1a1a1a] leading-relaxed">
                  <span className="font-mono-space text-[#c43a3a] font-bold block mb-1">Directions:</span>
                  Located along the main central concourse connected via paved pedestrian boulevards from the Main Campus Gate &amp; Transit Plaza (Sector 43, Faridabad).
                </div>
              )}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
};
