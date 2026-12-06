import React from 'react';
import { motion } from 'framer-motion';

export default function SectionHeader({ title, subtitle, light = false, centered = true, tag }) {
  return (
    <motion.div
      initial={{ opacity: 0, y: 20 }}
      whileInView={{ opacity: 1, y: 0 }}
      viewport={{ once: true }}
      transition={{ duration: 0.6 }}
      className={`${centered ? 'text-center mx-auto' : ''} max-w-3xl mb-12`}
    >
      {tag && (
        <p className={`font-body text-xs font-semibold tracking-widest3 uppercase mb-3 ${light ? 'text-white/50' : 'text-[#8B6F9E]'}`}>
          — {tag} —
        </p>
      )}
      <h2 className={`font-display font-light leading-tight mb-4 ${light ? 'text-white' : 'text-[#1A2D45]'}`}
          style={{ fontSize: 'clamp(1.8rem, 4vw, 3rem)' }}>
        {title}
      </h2>
      <div className={`${centered ? 'mx-auto' : ''} w-12 h-0.5 bg-[#8B6F9E] mb-5`} />
      {subtitle && (
        <p className={`font-body text-sm leading-relaxed font-light tracking-wide ${light ? 'text-white/55' : 'text-[#3D5A80]/65'}`}>
          {subtitle}
        </p>
      )}
    </motion.div>
  );
}