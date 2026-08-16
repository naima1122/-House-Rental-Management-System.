-- ============================================================
-- RentEase schema for Supabase
-- Run this once in the Supabase Dashboard -> SQL Editor
-- ============================================================

-- 1. Users (app-level accounts)
create table if not exists public.users (
  id uuid primary key default gen_random_uuid(),
  name text not null,
  email text not null unique,
  password_hash text not null,
  role text not null default 'user' check (role in ('admin', 'user')),
  created_at timestamptz not null default now()
);

-- 2. Properties
create table if not exists public.properties (
  id bigint generated always as identity primary key,
  title text not null,
  type text not null,
  location text not null,
  price numeric(12,2) not null,
  rooms integer not null default 0,
  description text default '',
  image text,
  created_at timestamptz not null default now()
);

-- 3. Rental requests
create table if not exists public.requests (
  id bigint generated always as identity primary key,
  property_id bigint not null references public.properties(id) on delete cascade,
  user_id uuid references public.users(id) on delete cascade,
  name text not null,
  email text not null,
  phone text not null,
  message text default '',
  move_in text,
  status text not null default 'pending' check (status in ('pending', 'approved', 'rejected')),
  created_at timestamptz not null default now()
);

-- 4. App sessions (token-based, like the local mode)
create table if not exists public.sessions (
  token text primary key,
  user_id uuid not null references public.users(id) on delete cascade,
  created_at timestamptz not null default now()
);

-- 5. Storage bucket for property images (public read so images render in the browser)
insert into storage.buckets (id, name, public)
values ('property-images', 'property-images', true)
on conflict (id) do nothing;

-- Allow the anon key to read images
create policy "public read property-images"
  on storage.objects for select
  to anon
  using (bucket_id = 'property-images');

-- Allow the anon key to upload / update images (RLS is enabled on storage)
create policy "public insert property-images"
  on storage.objects for insert
  to anon
  with check (bucket_id = 'property-images');

create policy "public update property-images"
  on storage.objects for update
  to anon
  using (bucket_id = 'property-images');

-- 6. Disable RLS so the app's anon key can use these tables
--    (the app does its own login check against users.password_hash).
alter table public.users disable row level security;
alter table public.properties disable row level security;
alter table public.requests disable row level security;
alter table public.sessions disable row level security;