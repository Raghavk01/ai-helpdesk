import React, { useState, useMemo } from 'react';
import { CAMPUS_BUILDINGS, ALL_BLOCKS, CAMPUS_PHOTOS } from '../data/mockData';
import { CampusBuilding, CampusPhoto } from '../types';
import { ChevronLeft, ChevronRight, Images, MousePointerClick } from 'lucide-react';

interface MapHotspot {
  blockLetter: string;
  label: string;
  left: number;
  top: number;
  width: number;
  height: number;
}

// Measured directly from the official campus map PNG (1922 x 616)
const MAP_HOTSPOTS: MapHotspot[] = [
  { blockLetter: 'Block A', label: 'A Block', left: 20.9, top: 20.2, width: 6.4, height: 6.6 },
  { blockLetter: 'Block B', label: 'B Block', left: 21.6, top: 48.6, width: 6.4, height: 6.6 },
  { blockLetter: 'Block C', label: 'C Block', left: 20.2, top: 67.0, width: 6.5, height: 6.6 },
  { blockLetter: 'Block E', label: 'E Block', left: 30.9, top: 10.0, width: 6.4, height: 6.6 },
  { blockLetter: 'Block F', label: 'F Block', left: 37.6, top: 10.0, width: 6.3, height: 6.6 },
  { blockLetter: 'Block M', label: 'M Block', left: 53.3, top: 7.2, width: 6.6, height: 6.6 },
  { blockLetter: 'Block N', label: 'N Block', left: 54.6, top: 16.2, width: 6.4, height: 6.6 },
  { blockLetter: 'Block L', label: 'L Block', left: 43.6, top: 32.6, width: 6.3, height: 6.6 },
  { blockLetter: 'Block K', label: 'K Block', left: 43.5, top: 43.4, width: 6.4, height: 6.6 },
  { blockLetter: 'Block G', label: 'G Block', left: 43.6, top: 56.8, width: 6.6, height: 6.6 },
  { blockLetter: 'Block H', label: 'H Block', left: 51.7, top: 55.5, width: 6.4, height: 6.6 },
  { blockLetter: 'Block I', label: 'I Block', left: 60.5, top: 55.5, width: 6.0, height: 6.6 },
  { blockLetter: 'Block Q', label: 'Dental College (Q)', left: 72.5, top: 18.8, width: 12.8, height: 7.4 },
];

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

  const selectByLetter = (blockLetter: string) => {
    const found = CAMPUS_BUILDINGS.find((b) => b.blockLetter === blockLetter);
    if (found) selectBuilding(found);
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
  const isOnMap = MAP_HOTSPOTS.some((h) => h.blockLetter === selectedBuilding.blockLetter);

  return (
    <div className="w-full">
      {/* Editorial Hero */}
      <div className="py-14 sm:py-16 px-6 sm:px-10 text-center border-b border-[rgba(26,26,26,0.08)] bg-[#fdfcf9]">
        <span className="font-mono-space text-[#c43a3a] tracking-[0.16em] block mb-2 font-bold text-xs">
          Manav Rachna University · Sector 43, Aravalli Hills
        </span>
        <h1 className="font-serif-cormorant text-4xl sm:text-6xl font-light tracking-tight text-[#1a1a1a] leading-tight my-3 italic">
          Interactive Campus Map
        </h1>
        <p className="text-sm sm:text-base text-[rgba(26,26,26,0.6)] max-w-2xl mx-auto leading-relaxed">
          Click any block directly on the campus map (or pick one below) to see real photos of what it looks like and view its floor directory.
        </p>
      </div>

      <div className="max-w-[1440px] mx-auto px-5 sm:px-8 py-10 sm:py-12 space-y-8">
        {/* Quick Block Selector Strip */}
        <div className="space-y-2.5 pb-3 border-b border-[rgba(26,26,26,0.08)]">
          <div className="flex items-center justify-between gap-2">
            <span className="font-mono-space text-[0.65rem] text-[rgba(26,26,26,0.5)] uppercase tracking-wider">
              Jump to Block:
            </span>
            <span className="font-mono-space text-[0.65rem] text-[#c43a3a] font-bold">
              {selectedBuilding.blockLetter} · {blockPhotos.length} photo{blockPhotos.length === 1 ? '' : 's'}
            </span>
          </div>

          <div className="flex items-center gap-1.5 overflow-x-auto pb-1 no-scrollbar">
            {ALL_BLOCKS.map((blk) => {
              const count = photoCounts[blk] || 0;
              const isSelected = selectedBuilding.blockLetter === blk;
              return (
                <button
                  key={blk}
                  onClick={() => selectByLetter(blk)}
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

        {/* Side-by-Side: Interactive Campus Map (left) + Selected Block Photos (right) */}
        <div className="grid grid-cols-1 xl:grid-cols-[1.45fr_1fr] gap-8 items-start">
          {/* Left: Official Isometric Map + Block Info */}
          <div className="space-y-6">
            <div className="border border-[#1a1a1a] bg-[#081520] overflow-hidden shadow-sm">
              <div className="relative w-full">
                <img
                  src="/assets/aistudio/image_ad435be0.png"
                  alt="Manav Rachna University Sector 43 Campus Map"
                  className="w-full h-auto block select-none"
                  draggable={false}
                />

                {/* Clickable hotspots aligned directly over each block label on the map */}
                {MAP_HOTSPOTS.map((spot) => {
                  const isSelected = selectedBuilding.blockLetter === spot.blockLetter;
                  const count = photoCounts[spot.blockLetter] || 0;
                  return (
                    <button
                      key={spot.blockLetter}
                      type="button"
                      onClick={() => selectByLetter(spot.blockLetter)}
                      aria-label={`View photos of ${spot.blockLetter}`}
                      title={`${spot.label}${count > 0 ? ` · ${count} photo${count > 1 ? 's' : ''}` : ' · photo coming soon'}`}
                      style={{
                        left: `${spot.left}%`,
                        top: `${spot.top}%`,
                        width: `${spot.width}%`,
                        height: `${spot.height}%`,
                      }}
                      className={`absolute rounded-full transition-all cursor-pointer focus:outline-none ${
                        isSelected
                          ? 'ring-[3px] ring-[#ef4444] bg-[#ef4444]/20 shadow-[0_0_16px_rgba(239,68,68,0.85)]'
                          : 'hover:ring-2 hover:ring-white/90 hover:bg-white/15'
                      }`}
                    />
                  );
                })}
              </div>

              <div className="bg-[#0e1c28] text-white/85 px-4 py-2.5 flex flex-wrap items-center justify-between gap-2 text-[11px] font-mono-space border-t border-white/10">
                <span className="inline-flex items-center gap-1.5">
                  <MousePointerClick className="w-3.5 h-3.5 text-[#f87171]" />
                  <span>
                    Click any block label on the map to preview it beside it
                  </span>
                </span>
                <span className="text-[#fca5a5] font-bold">
                  Selected: {selectedBuilding.blockLetter}
                  {!isOnMap && ' (not labeled on map)'}
                </span>
              </div>
            </div>

            {/* Selected Block Details & Floor Directory */}
            <div className="border border-[rgba(26,26,26,0.12)] bg-white p-6 space-y-5">
              <div className="flex flex-col sm:flex-row sm:items-start sm:justify-between gap-3">
                <div>
                  <span className="font-mono-space text-[#c43a3a] text-xs font-bold block mb-1">
                    {selectedBuilding.category} Facility
                  </span>
                  <h2 className="font-serif-cormorant text-2xl sm:text-3xl font-semibold text-[#1a1a1a] leading-tight">
                    {selectedBuilding.name}
                  </h2>
                </div>
                <div className="text-xs font-mono-space text-[#555] bg-[#fdfcf9] border border-[rgba(26,26,26,0.08)] px-3 py-2 whitespace-nowrap">
                  <span className="font-bold text-[#1a1a1a] block">Access Hours</span>
                  <span>{selectedBuilding.hours}</span>
                </div>
              </div>

              <p className="text-sm text-[rgba(26,26,26,0.7)] leading-relaxed">
                {selectedBuilding.description}
              </p>

              <div className="space-y-2.5 pt-2 border-t border-[rgba(26,26,26,0.08)]">
                <span className="font-mono-space text-[0.65rem] text-[rgba(26,26,26,0.5)] uppercase tracking-wider block">
                  Floor Directory
                </span>
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
                  {selectedBuilding.floors.map((fl, fIdx) => (
                    <div key={fIdx} className="p-3 bg-[#fdfcf9] border border-[rgba(26,26,26,0.08)] text-xs">
                      <div className="font-mono-space font-bold text-[#1a1a1a] mb-1">{fl.floor}</div>
                      <div className="text-[rgba(26,26,26,0.65)] space-y-0.5">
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
                  className="px-5 py-2.5 bg-[#1a1a1a] text-white font-mono-space uppercase tracking-wider text-xs hover:bg-black transition-colors cursor-pointer"
                >
                  {showDirections ? 'Hide Walking Route' : `Navigate to ${selectedBuilding.blockLetter}`}
                </button>

                {showDirections && (
                  <div className="mt-3 p-3.5 border border-[#c43a3a]/30 bg-[#fffdfd] text-xs text-[#1a1a1a] leading-relaxed">
                    <span className="font-mono-space text-[#c43a3a] font-bold block mb-1">Directions:</span>
                    Enter from Main Gate (Gate 1) off Surajkund–Badkhal Road and follow the central paved boulevard directly to {selectedBuilding.blockLetter}.
                  </div>
                )}
              </div>
            </div>
          </div>

          {/* Right: Live "What It Looks Like" Photo Showcase */}
          <aside className="border border-[rgba(26,26,26,0.12)] bg-white p-5 sm:p-6 space-y-4">
            <div className="flex items-center justify-between border-b border-[rgba(26,26,26,0.08)] pb-3">
              <div>
                <span className="font-mono-space text-[10px] uppercase tracking-widest text-[#c43a3a] font-bold block">
                  What It Looks Like
                </span>
                <h3 className="font-serif-cormorant text-2xl font-semibold text-[#1a1a1a] leading-tight">
                  {selectedBuilding.blockLetter} Photos
                </h3>
              </div>
              <span className="font-mono-space text-xs text-[rgba(26,26,26,0.55)]">
                {blockPhotos.length} photo{blockPhotos.length === 1 ? '' : 's'}
              </span>
            </div>

            {activePhoto ? (
              <div className="space-y-3">
                <div className="relative bg-[#111111] aspect-[16/10] overflow-hidden border border-[#1a1a1a]">
                  <img
                    src={activePhoto.url}
                    alt={activePhoto.title}
                    className="w-full h-full object-cover"
                  />
                  <span className="absolute top-2.5 left-2.5 bg-[#1a1a1a]/90 text-white font-mono-space px-2.5 py-0.5 text-[11px] font-bold border border-white/20">
                    {selectedBuilding.blockLetter}
                  </span>
                  <span className="absolute top-2.5 right-2.5 bg-[#1a1a1a]/90 text-white font-mono-space px-2 py-0.5 text-[11px] border border-white/20">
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
                        className="absolute left-2.5 top-1/2 -translate-y-1/2 bg-[#1a1a1a]/85 hover:bg-[#c43a3a] text-white p-1.5 transition-colors cursor-pointer"
                      >
                        <ChevronLeft className="w-5 h-5" />
                      </button>
                      <button
                        type="button"
                        aria-label="Next photo"
                        onClick={() => setActivePhotoIdx((safeIdx + 1) % blockPhotos.length)}
                        className="absolute right-2.5 top-1/2 -translate-y-1/2 bg-[#1a1a1a]/85 hover:bg-[#c43a3a] text-white p-1.5 transition-colors cursor-pointer"
                      >
                        <ChevronRight className="w-5 h-5" />
                      </button>
                    </>
                  )}
                </div>

                {/* Caption */}
                <div className="bg-[#fdfcf9] border border-[rgba(26,26,26,0.08)] px-3.5 py-2.5">
                  <div className="font-serif-cormorant text-lg font-semibold text-[#1a1a1a] leading-snug">
                    {activePhoto.title}
                  </div>
                  <div className="font-mono-space text-[10px] text-[rgba(26,26,26,0.55)] mt-0.5">
                    {activePhoto.location}
                  </div>
                </div>

                {/* Thumbnails of ALL photos for this block */}
                {blockPhotos.length > 1 && (
                  <div className="space-y-2">
                    <span className="font-mono-space text-[10px] uppercase tracking-wider text-[rgba(26,26,26,0.5)] block">
                      All Photos of {selectedBuilding.blockLetter} ({blockPhotos.length})
                    </span>
                    <div className="grid grid-cols-2 sm:grid-cols-3 gap-2">
                      {blockPhotos.map((photo, idx) => (
                        <button
                          key={photo.id}
                          type="button"
                          onClick={() => setActivePhotoIdx(idx)}
                          title={photo.title}
                          className={`text-left overflow-hidden border transition-all cursor-pointer bg-white ${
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
                          <div className="px-1.5 py-1 text-[10px] font-mono-space text-[#1a1a1a] truncate">
                            {photo.title}
                          </div>
                        </button>
                      ))}
                    </div>
                  </div>
                )}
              </div>
            ) : (
              <div className="aspect-[16/10] bg-[#111111] text-[#fdfcf9] border border-[#1a1a1a] flex flex-col items-center justify-center text-center px-6">
                <span className="font-mono-space text-xs font-bold uppercase tracking-[0.18em] text-[#f87171]">
                  {selectedBuilding.blockLetter}
                </span>
                <p className="font-serif-cormorant text-2xl font-light mt-1.5">
                  Photo Coming Soon
                </p>
                <p className="text-xs text-white/70 mt-1.5 leading-relaxed">
                  No verified photo for {selectedBuilding.blockLetter} has been archived yet. Click another block on the map to see its pictures.
                </p>
              </div>
            )}
          </aside>
        </div>

        {/* All Verified Blocks Grid */}
        <div className="space-y-3 pt-4 border-t border-[rgba(26,26,26,0.08)]">
          <span className="font-mono-space text-[0.65rem] text-[rgba(26,26,26,0.5)] uppercase tracking-wider block">
            All Verified Campus Blocks ({CAMPUS_BUILDINGS.length})
          </span>
          <div className="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-5 lg:grid-cols-7 gap-2.5">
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
    </div>
  );
};
