import type { CSSProperties, ReactNode } from 'react';
import { useInView } from '../../hooks/useInView';

interface RevealProps {
  children: ReactNode;
  className?: string;
  /** Stagger delay in milliseconds. */
  delay?: number;
  as?: 'div' | 'li';
  id?: string;
}

/**
 * Animates the first entry of public section content as it scrolls into view.
 */
export default function Reveal({ children, className = '', delay = 0, as = 'div', id }: RevealProps) {
  const [ref, inView] = useInView<HTMLDivElement>({ threshold: 0.1 });
  const Tag = as as 'div';
  return (
    <Tag
      ref={ref}
      id={id}
      style={{ '--reveal-delay': `${delay}ms` } as CSSProperties}
      className={`reveal ${inView ? 'is-visible' : ''} ${className}`}
    >
      {children}
    </Tag>
  );
}
