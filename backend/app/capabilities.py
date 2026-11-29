import os

PHASE = 1

def capabilities():
    features = [('dashboards', 'Dashboards and batch details', 1), ('issue', 'Batch creation and voice commands', 2), ('acknowledgement', 'Contractor acknowledgement', 2), ('returns', 'Returns and wage acceptance', 3), ('payments', 'Payment receipt and why-timeline', 3), ('sharing', 'WhatsApp receipt sharing', 3), ('evidence', 'Evidence and discrepancy flags', 4), ('rework', 'Partial returns and rework', 5), ('disputes', 'Dispute resolution', 6), ('allocation', 'Multi-batch payments', 7), ('exports', 'Advanced voice and export', 8), ('offline', 'Sync and offline recovery', 9), ('languages', 'Languages and reminders', 10), ('vision', 'Assistive vision and mediation', 11)]
    return {'phase': PHASE, 'ai_status': 'AI enhancement: key not set' if not os.getenv('LLM_API_KEY') else 'AI enhancement: configured', 'features': [{'id': i, 'label': label, 'phase': p, 'status': 'Working' if p <= PHASE else f'Pending · Phase {p}'} for i, label, p in features]}
