import React, { useState } from 'react';
import { Copy, Check, X } from 'lucide-react';

interface EmergencyModalProps {
  isOpen: boolean;
  onClose: () => void;
}

export const EmergencyModal: React.FC<EmergencyModalProps> = ({ isOpen, onClose }) => {
  const [copiedNumber, setCopiedNumber] = useState<string | null>(null);

  if (!isOpen) return null;

  const handleCopy = (num: string) => {
    navigator.clipboard.writeText(num);
    setCopiedNumber(num);
    setTimeout(() => setCopiedNumber(null), 2000);
  };

  return (
    <div className="fixed inset-0 z-50 bg-[#1a1a1a]/60 backdrop-blur-xs flex items-center justify-center p-4">
      <div className="bg-[#fdfdfc] border border-[rgba(26,26,26,0.15)] max-w-lg w-full p-6 sm:p-8 shadow-2xl animate-in fade-in duration-200">
        {/* Header */}
        <div className="flex items-start justify-between pb-4 border-b border-[rgba(26,26,26,0.08)]">
          <div>
            <span className="font-mono-space text-[#991b1b] font-bold block mb-1">
              Official Campus Helplines
            </span>
            <h3 className="font-serif-cormorant text-2xl sm:text-3xl font-semibold text-[#1a1a1a]">
              24/7 Campus Emergency Desk
            </h3>
          </div>
          <button
            onClick={onClose}
            aria-label="Close emergency contacts"
            className="p-1 text-[#666] hover:text-[#1a1a1a] cursor-pointer"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        {/* Verified MRU Hotlines (manavrachna.edu.in) */}
        <div className="py-6 space-y-4 text-xs">
          {/* MRU General Campus Enquiry & Proctor Office */}
          <div className="p-4 border border-[#991b1b]/30 bg-[#fdf2f2] flex items-center justify-between gap-4">
            <div>
              <div className="font-serif-cormorant text-xl font-bold text-[#1a1a1a]">
                MRU Campus Enquiry & Proctor Office
              </div>
              <div className="text-[#666] text-[11px] mt-0.5">
                General campus desk (0129-4268500 / 0129-4198000) & Proctor Office (0129-4268280)
              </div>
              <div className="font-mono-space text-[#991b1b] font-bold text-sm mt-1">
                0129-4268500 · Proctor: 0129-4268280
              </div>
            </div>

            <div className="flex items-center gap-2 shrink-0">
              <button
                onClick={() => handleCopy('0129-4268500')}
                className="p-2 border border-[#991b1b]/30 bg-white hover:bg-slate-50 cursor-pointer"
                title="Copy phone"
              >
                {copiedNumber === '0129-4268500' ? (
                  <Check className="w-3.5 h-3.5 text-[#065f46]" />
                ) : (
                  <Copy className="w-3.5 h-3.5 text-[#1a1a1a]" />
                )}
              </button>
              <a
                href="tel:01294268500"
                className="px-3 py-2 bg-[#991b1b] text-white font-mono-space hover:bg-[#7f1d1d] uppercase transition-colors"
              >
                Call
              </a>
            </div>
          </div>

          {/* Department of Student Welfare (DSW) */}
          <div className="p-4 border border-[#a37d58]/40 bg-[#fffdf9] flex items-center justify-between gap-4">
            <div>
              <div className="font-serif-cormorant text-xl font-bold text-[#1a1a1a]">
                Department of Student Welfare (DSW)
              </div>
              <div className="text-[#666] text-[11px] mt-0.5">
                Block J, First Floor · deanstudents@mru.edu.in
              </div>
              <div className="font-mono-space text-[#a37d58] font-bold text-sm mt-1">
                0129-4268668
              </div>
            </div>

            <div className="flex items-center gap-2 shrink-0">
              <button
                onClick={() => handleCopy('0129-4268668')}
                className="p-2 border border-[#a37d58]/40 bg-white hover:bg-slate-50 cursor-pointer"
                title="Copy phone"
              >
                {copiedNumber === '0129-4268668' ? (
                  <Check className="w-3.5 h-3.5 text-[#065f46]" />
                ) : (
                  <Copy className="w-3.5 h-3.5 text-[#1a1a1a]" />
                )}
              </button>
              <a
                href="tel:01294268668"
                className="px-3 py-2 bg-[#1a1a1a] text-white font-mono-space hover:bg-black uppercase transition-colors"
              >
                Call
              </a>
            </div>
          </div>

          {/* National Anti-Ragging Helpline */}
          <div className="p-4 border border-[rgba(26,26,26,0.12)] bg-white flex items-center justify-between gap-4">
            <div>
              <div className="font-serif-cormorant text-xl font-bold text-[#1a1a1a]">
                National Anti-Ragging Helpline (24/7)
              </div>
              <div className="text-[#666] text-[11px] mt-0.5">
                Toll-free national helpline · helpline@antiragging.in · help@mru.edu.in
              </div>
              <div className="font-mono-space text-[#1a1a1a] font-bold text-sm mt-1">
                1800-180-5522
              </div>
            </div>

            <div className="flex items-center gap-2 shrink-0">
              <button
                onClick={() => handleCopy('1800-180-5522')}
                className="p-2 border border-[rgba(26,26,26,0.12)] bg-white hover:bg-slate-50 cursor-pointer"
                title="Copy phone"
              >
                {copiedNumber === '1800-180-5522' ? (
                  <Check className="w-3.5 h-3.5 text-[#065f46]" />
                ) : (
                  <Copy className="w-3.5 h-3.5 text-[#1a1a1a]" />
                )}
              </button>
              <a
                href="tel:18001805522"
                className="px-3 py-2 bg-[#1a1a1a] text-white font-mono-space hover:bg-black uppercase transition-colors"
              >
                Call
              </a>
            </div>
          </div>
        </div>

        <div className="pt-4 border-t border-[rgba(26,26,26,0.08)] text-[11px] font-mono-space text-[rgba(26,26,26,0.62)] text-center">
          Please use the Call buttons above to contact MRU directly — this web portal does not dispatch campus patrol.
        </div>
      </div>
    </div>
  );
};
