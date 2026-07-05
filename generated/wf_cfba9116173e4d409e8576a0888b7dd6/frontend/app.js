const API_BASE_URL = '/api';

document.addEventListener('DOMContentLoaded', () => {
    loadNotes();

    const noteForm = document.getElementById('note-form');
    noteForm.addEventListener('submit', async (e) => {
        e.preventDefault();
        const title = document.getElementById('note-title').value.trim();
        const content = document.getElementById('note-content').value.trim();

        if (!title || !content) {
            alert('Bitte Titel und Inhalt eingeben.');
            return;
        }

        await addNote(title, content);
        noteForm.reset();
    });
});

async function loadNotes() {
    const notesContainer = document.getElementById('notes-container');
    notesContainer.innerHTML = '<p>Lade Notizen...</p>';

    try {
        const response = await fetch(`${API_BASE_URL}/notes`);
        if (!response.ok) {
            throw new Error('Fehler beim Laden der Notizen');
        }
        const notes = await response.json();
        renderNotes(notes);
    } catch (error) {
        notesContainer.innerHTML = '<p>Fehler beim Laden der Notizen. Bitte stelle sicher, dass das Backend läuft.</p>';
        console.error(error);
    }
}

function renderNotes(notes) {
    const notesContainer = document.getElementById('notes-container');
    notesContainer.innerHTML = '';

    if (notes.length === 0) {
        notesContainer.innerHTML = '<p>Noch keine Notizen vorhanden. Erstelle deine erste Notiz!</p>';
        return;
    }

    notes.forEach(note => {
        const noteCard = document.createElement('div');
        noteCard.className = 'note-card';
        noteCard.innerHTML = `
            <h3>${escapeHtml(note.title)}</h3>
            <p>${escapeHtml(note.content)}</p>
            <div class="note-card-actions">
                <button class="delete-btn" data-id="${note.id}">Löschen</button>
            </div>
        `;
        notesContainer.appendChild(noteCard);
    });

    // Attach delete event listeners
    document.querySelectorAll('.delete-btn').forEach(btn => {
        btn.addEventListener('click', async (e) => {
            const noteId = e.target.getAttribute('data-id');
            await deleteNote(noteId);
        });
    });
}

async function addNote(title, content) {
    try {
        const response = await fetch(`${API_BASE_URL}/notes`, {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json'
            },
            body: JSON.stringify({ title, content })
        });

        if (!response.ok) {
            throw new Error('Fehler beim Erstellen der Notiz');
        }

        loadNotes();
    } catch (error) {
        alert('Fehler beim Erstellen der Notiz.');
        console.error(error);
    }
}

async function deleteNote(noteId) {
    if (!confirm('Möchtest du diese Notiz wirklich löschen?')) {
        return;
    }

    try {
        const response = await fetch(`${API_BASE_URL}/notes/${noteId}`, {
            method: 'DELETE'
        });

        if (!response.ok) {
            throw new Error('Fehler beim Löschen der Notiz');
        }

        loadNotes();
    } catch (error) {
        alert('Fehler beim Löschen der Notiz.');
        console.error(error);
    }
}

function escapeHtml(text) {
    if (typeof text !== 'string') return text;
    const map = {
        '&': '&amp;',
        '<': '&lt;',
        '>': '&gt;',
        '"': '&quot;',
        "'": '&#039;'
    };
    return text.replace(/[&<>"']/g, function(m) { return map[m]; });
}