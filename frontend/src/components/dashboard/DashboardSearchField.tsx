import type { ComponentPropsWithRef } from 'react';
import DashboardIcon from './DashboardIcon';

export default function DashboardSearchField({ className = '', ...input }: ComponentPropsWithRef<'input'>) {
  return (
    <span className="dashboard-search-field">
      <DashboardIcon name="search" width={16} height={16} />
      <input {...input} type="search" className={`dashboard-panel dashboard-field w-full ${className}`} />
    </span>
  );
}
