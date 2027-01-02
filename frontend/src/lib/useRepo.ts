import { useQuery } from '@tanstack/react-query'

import { api, type Repo } from './api'

export const isBusy = (repo: Repo) => repo.status === 'queued' || repo.status === 'indexing'

export const useRepos = () =>
  useQuery({
    queryKey: ['repos'],
    queryFn: api.repos,
    refetchInterval: (q) => (q.state.data?.some(isBusy) ? 2500 : false),
  })

export const useRepo = (id: string) =>
  useQuery({
    queryKey: ['repo', id],
    queryFn: () => api.repo(id),
    refetchInterval: (q) => (q.state.data && isBusy(q.state.data) ? 2500 : false),
  })

export const useProgress = (repo: Repo) =>
  useQuery({
    queryKey: ['job', repo.job_id],
    queryFn: () => api.job(repo.job_id!),
    enabled: isBusy(repo) && repo.job_id !== null,
    refetchInterval: 2000,
  }).data?.progress ?? 0
