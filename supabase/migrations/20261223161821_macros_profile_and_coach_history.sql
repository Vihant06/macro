alter table public.profiles
  add column if not exists age integer,
  add column if not exists sex text,
  add column if not exists height_cm numeric,
  add column if not exists weight_kg numeric,
  add column if not exists body_fat numeric,
  add column if not exists activity_level text,
  add column if not exists fitness_goal text,
  add column if not exists dietary_preference text,
  add column if not exists experience_level text,
  add column if not exists training_days integer,
  add column if not exists equipment text[];

create table public.macros_coach_conversations (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references auth.users(id) on delete cascade,
  title text not null check (char_length(title) between 1 and 120),
  updated_at timestamptz not null default now(),
  unique (id, user_id)
);

create index macros_coach_conversations_owner_updated
  on public.macros_coach_conversations(user_id, updated_at desc);

create table public.macros_coach_turns (
  id uuid primary key default gen_random_uuid(),
  conversation_id uuid not null,
  user_id uuid not null,
  prompt text not null,
  reply text,
  error text,
  context jsonb,
  created_at timestamptz not null default now(),
  foreign key (conversation_id, user_id)
    references public.macros_coach_conversations(id, user_id) on delete cascade
);

create index macros_coach_turns_thread_created
  on public.macros_coach_turns(conversation_id, created_at, id);

alter table public.macros_coach_conversations enable row level security;
alter table public.macros_coach_turns enable row level security;
revoke all on public.macros_coach_conversations, public.macros_coach_turns from anon, authenticated;
grant select, insert on public.macros_coach_conversations to authenticated;
grant select on public.macros_coach_turns to authenticated;
grant select, insert, update on public.macros_coach_conversations, public.macros_coach_turns to service_role;

create policy macros_conversations_select_own on public.macros_coach_conversations
  for select to authenticated using ((select auth.uid()) = user_id);
create policy macros_conversations_insert_own on public.macros_coach_conversations
  for insert to authenticated with check ((select auth.uid()) = user_id);
create policy macros_turns_select_own on public.macros_coach_turns
  for select to authenticated using ((select auth.uid()) = user_id);

create function public.macros_save_profile(p_user_id uuid, p_profile jsonb, p_targets jsonb default null)
returns void language plpgsql security invoker set search_path = '' as $$
declare stats public.profiles;
declare targets public.nutrition_targets;
begin
  select * into stats from jsonb_populate_record(null::public.profiles, p_profile);
  insert into public.profiles (id, age, sex, height_cm, weight_kg, body_fat, activity_level, fitness_goal, dietary_preference)
  values (p_user_id, stats.age, stats.sex, stats.height_cm, stats.weight_kg, stats.body_fat, stats.activity_level,
          stats.fitness_goal, stats.dietary_preference)
  on conflict (id) do update set
    age = excluded.age, sex = excluded.sex, height_cm = excluded.height_cm, weight_kg = excluded.weight_kg,
    body_fat = excluded.body_fat, activity_level = excluded.activity_level, fitness_goal = excluded.fitness_goal,
    dietary_preference = excluded.dietary_preference, updated_at = now();

  if p_targets is not null then
    select * into targets from jsonb_populate_record(null::public.nutrition_targets, p_targets);
    insert into public.nutrition_targets
      (user_id, target_date, calories, protein_g, carbs_g, fat_g, bmr_calories, maintenance_calories, goal)
    values (p_user_id, targets.target_date, targets.calories, targets.protein_g, targets.carbs_g,
            targets.fat_g, targets.bmr_calories, targets.maintenance_calories, targets.goal)
    on conflict (user_id, target_date) do update set
      calories = excluded.calories, protein_g = excluded.protein_g, carbs_g = excluded.carbs_g,
      fat_g = excluded.fat_g, bmr_calories = excluded.bmr_calories,
      maintenance_calories = excluded.maintenance_calories, goal = excluded.goal;
  end if;
end;
$$;

revoke execute on function public.macros_save_profile(uuid, jsonb, jsonb) from public, anon, authenticated;
grant execute on function public.macros_save_profile(uuid, jsonb, jsonb) to service_role;
