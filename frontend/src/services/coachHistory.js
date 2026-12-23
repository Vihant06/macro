import { supabase } from './supabase';

export const coachHistory = {
  async list() {
    const { data, error } = await supabase.from('macros_coach_conversations')
      .select('id,title').order('updated_at', { ascending: false });
    if (error) throw error;
    return data;
  },

  async create(userId, title) {
    const { data, error } = await supabase.from('macros_coach_conversations')
      .insert({ user_id: userId, title: Array.from(title.trim()).slice(0, 120).join('') })
      .select('id,title').single();
    if (error) throw error;
    return data;
  },

  async messages(conversationId) {
    const { data, error } = await supabase.from('macros_coach_turns')
      .select('id,prompt,reply,error,created_at').eq('conversation_id', conversationId)
      .order('created_at').order('id');
    if (error) throw error;
    return data.flatMap(turn => {
      const time = new Date(turn.created_at).toLocaleTimeString('en-US', { hour: '2-digit', minute: '2-digit' });
      const messages = [{ id: turn.id + '-user', role: 'user', text: turn.prompt, time }];
      if (turn.reply || turn.error) {
        messages.push({ id: turn.id + '-reply', role: 'assistant', text: turn.reply || turn.error, time });
      }
      return messages;
    });
  },
};
