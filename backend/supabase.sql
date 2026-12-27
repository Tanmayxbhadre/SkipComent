create table if not exists public.skip_libraries (
 owner uuid primary key references auth.users(id) on delete cascade,
 library jsonb not null check (jsonb_typeof(library)='object' and octet_length(library::text)<24000)
);
alter table public.skip_libraries enable row level security;
revoke all on public.skip_libraries from anon, public;
grant select, insert, update, delete on public.skip_libraries to authenticated;
drop policy if exists own_library on public.skip_libraries;
create policy own_library on public.skip_libraries for all to authenticated
using ((select auth.uid())=owner) with check ((select auth.uid())=owner);
