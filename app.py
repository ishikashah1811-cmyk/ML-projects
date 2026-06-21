import streamlit as st
import os
import pandas as pd
from datetime import datetime
import torch
import torch.nn as nn
import torch.optim as optim
import math
from sklearn.model_selection import train_test_split
from datasets import load_dataset
import time

STORAGE_DIR = "app_storage"
DB_FILE = os.path.join(STORAGE_DIR, "database.csv")
if not os.path.exists(STORAGE_DIR):
    os.makedirs(STORAGE_DIR)

# --- 🧠 TRANSFORMER DECODER ARCHITECTURE ---
class PositionalEncoding(nn.Module):
    def __init__(self, d_model, max_len=50):
        super(PositionalEncoding, self).__init__()
        pe = torch.zeros(max_len, d_model)
        position = torch.arange(0, max_len, dtype=torch.float).unsqueeze(1)
        div_term = torch.exp(torch.arange(0, d_model, 2).float() * (-math.log(10000.0) / d_model))
        pe[:, 0::2] = torch.sin(position * div_term)
        pe[:, 1::2] = torch.cos(position * div_term)
        self.register_buffer('pe', pe.unsqueeze(0))

    def forward(self, x):
        return x + self.pe[:, :x.size(1)]

class GenuineTransformerBrain(nn.Module):
    def __init__(self, vocab_size, embedding_dim, hidden_dim, output_len):
        super(GenuineTransformerBrain, self).__init__()
        self.embedding = nn.Embedding(vocab_size, embedding_dim, padding_idx=0)
        self.pos_encoder = PositionalEncoding(embedding_dim, max_len=50)
        
        encoder_layer = nn.TransformerEncoderLayer(
            d_model=embedding_dim, 
            nhead=4, 
            dim_feedforward=hidden_dim, 
            batch_first=True,
            dropout=0.1
        )
        self.transformer_encoder = nn.TransformerEncoder(encoder_layer, num_layers=2)
        
        self.projection = nn.Linear(15, output_len)
        self.fc = nn.Linear(embedding_dim, vocab_size)

    def forward(self, x):
        embedded = self.embedding(x) * math.sqrt(x.size(-1))
        embedded = self.pos_encoder(embedded)
        transformer_out = self.transformer_encoder(embedded)
        
        transformer_out = transformer_out.transpose(1, 2)
        projected_out = self.projection(transformer_out)
        projected_out = projected_out.transpose(1, 2)
        
        logits = self.fc(projected_out)
        return logits


# --- FRONTEND UI NAVIGATION TABS ---
st.set_page_config(page_title="Genuine Transformer Lab", layout="centered")
st.title("🚀 Genuine Transformer Decoder Lab")

tab1, tab2 = st.tabs(["📊 Data & Training Hub", "🔮 Test the Brain (Inference)"])

current_db_size = 0
if os.path.exists(DB_FILE):
    try:
        temp_df = pd.read_csv(DB_FILE)
        current_db_size = len(temp_df)
    except:
        current_db_size = 0

# =====================================================================
# TAB 1: DATASET GENERATION AND TRAINING CONTROL
# =====================================================================
with tab1:
    st.header("⚙️ Pipeline & Transformer Control")
    st.write("Fetch thousands of clean, pre-built human descriptions instantly from Hugging Face.")

    dataset_size = st.slider("Select dataset scaling size:", min_value=500, max_value=5000, value=2000, step=500)

    if st.button("🚀 Compile External Dataset Instantly"):
        st.info(f"Connecting to Hugging Face repository... Fetching {dataset_size} pristine rows...")
        
        try:
            # 🛠️ THE INDEXING FIX: Changed split from "train" to "test" to match source files
            hf_data = load_dataset("phiyodr/flickr30k_long", split="test", streaming=True)
            iterator = iter(hf_data)
            
            compiled_rows = []
            progress_bar = st.progress(0)
            status_text = st.empty()
            
            for idx in range(dataset_size):
                try:
                    sample = next(iterator)
                except StopIteration:
                    break
                
                raw_caption = sample.get("caption", "")
                if not raw_caption or len(raw_caption.split()) < 5:
                    continue
                
                clean_caption = raw_caption.lower().replace(".", "").replace(",", "").replace("!", "").replace("?", "")
                words = clean_caption.split()
                
                simulated_keywords = " ".join(words[:5]) if len(words) >= 5 else " ".join(words)
                
                compiled_rows.append({
                    "saved_image_path": "huggingface_source",
                    "extracted_keywords": simulated_keywords,
                    "ai_generated_paragraph": clean_caption,
                    "timestamp": datetime.now().strftime("%Y%m%d_%H%M%S")
                })
                
                if idx % 100 == 0:
                    progress_bar.progress(int((idx / dataset_size) * 100))
                    status_text.text(f"📥 Processed {idx} / {dataset_size} text strings...")

            df = pd.DataFrame(compiled_rows)
            df.to_csv(DB_FILE, index=False)
            
            st.success(f"🎉 Successfully built a local dataset with {len(df)} rows of clean human grammar!")
            st.balloons()
            st.rerun()
            
        except Exception as e:
            st.error(f"Failed to fetch dataset: {str(e)}")

    st.markdown("---")

    if os.path.exists(DB_FILE) and current_db_size > 0:
        st.subheader("🔬 Optimization Dashboard")
        history_df = pd.read_csv(DB_FILE)
        st.metric(label="📊 Total Rows Available for Backpropagation", value=f"{current_db_size}")
        
        pretrain_mode = st.checkbox(
            label="🧠 Activate Self-Supervised Grammar Pre-Training", 
            value=False,
            help="When checked, the model routes paragraphs into both input and output slots to master grammar before mapping images."
        )
        
        button_label = "⚡ Run Phase 1: Grammar Pre-Training" if pretrain_mode else "⚡ Run Phase 2: Multimodal Image Training"
        
        if st.button(button_label):
            all_text = " ".join(history_df["extracted_keywords"].fillna("").tolist() + history_df["ai_generated_paragraph"].fillna("").tolist())
            vocab = sorted(list(set(all_text.split())))
            
            word_to_idx = {word: idx + 1 for idx, word in enumerate(vocab)}
            word_to_idx["<PAD>"] = 0
            
            def text_to_sequence(text_list, max_len=30):
                sequences = []
                for text in text_list:
                    tokens = str(text).split()[:max_len]
                    idx_seq = [word_to_idx.get(t, 0) for t in tokens]
                    idx_seq += [0] * (max_len - len(idx_seq))
                    sequences.append(idx_seq)
                return torch.tensor(sequences, dtype=torch.long)

            if pretrain_mode:
                X_seq = text_to_sequence(history_df["ai_generated_paragraph"].fillna("").tolist(), max_len=15)
            else:
                X_seq = text_to_sequence(history_df["extracted_keywords"].fillna("").tolist(), max_len=15)
                
            y_seq = text_to_sequence(history_df["ai_generated_paragraph"].fillna("").tolist(), max_len=30)

            X_train, X_val, y_train, y_val = train_test_split(X_seq, y_seq, test_size=0.2, random_state=42)

            if "trained_transformer_weights" in st.session_state:
                model = GenuineTransformerBrain(vocab_size=len(word_to_idx), embedding_dim=64, hidden_dim=128, output_len=30)
                model.load_state_dict(st.session_state["trained_transformer_weights"])
            else:
                model = GenuineTransformerBrain(vocab_size=len(word_to_idx), embedding_dim=64, hidden_dim=128, output_len=30)
                
            criterion = nn.CrossEntropyLoss(ignore_index=0)
            optimizer = optim.AdamW(model.parameters(), lr=0.002, weight_decay=0.01)

            progress_bar_loop = st.progress(0)
            status_update = st.empty()
            chart_placeholder = st.empty()
            
            train_loss_history = []
            val_loss_history = []

            for epoch in range(120):
                model.train()
                optimizer.zero_grad()
                outputs = model(X_train)
                loss = criterion(outputs.view(-1, len(word_to_idx)), y_train.view(-1))
                loss.backward()
                optimizer.step()
                
                model.eval()
                with torch.no_grad():
                    val_outputs = model(X_val)
                    val_loss = criterion(val_outputs.view(-1, len(word_to_idx)), y_val.view(-1))

                train_loss_history.append(loss.item())
                val_loss_history.append(val_loss.item())
                
                loss_history_df = pd.DataFrame({
                    "Transformer Training Loss": train_loss_history,
                    "Transformer Validation Loss": val_loss_history
                })
                
                if epoch % 5 == 0:
                    progress_bar_loop.progress(int((epoch / 120) * 100))
                    status_update.text(f"🔄 Epoch {epoch}/120 | Loss: {loss.item():.4f} | Val Loss: {val_loss.item():.4f}")
                    chart_placeholder.line_chart(loss_history_df)
                    time.sleep(0.01)

            progress_bar_loop.progress(100)
            status_update.text("🎉 Session training cycle finalized successfully!")
            
            st.session_state["trained_transformer_weights"] = model.state_dict()
            st.session_state["word_dictionary"] = word_to_idx
            st.success("🏆 Weights successfully optimized and committed to local runtime state!")

# =====================================================================
# TAB 2: INTERACTIVE LIVE USER INFERENCE HUB
# =====================================================================
with tab2:
    st.header("🔮 Transformer Inference Space")
    
    if "trained_transformer_weights" not in st.session_state or "word_dictionary" not in st.session_state:
        st.warning("⚠️ No transformer parameters found in active memory session. Go to Tab 1 and compile/train your model first!")
    else:
        st.success("🤖 Attention Architecture Standing By!")
        
        word_to_idx = st.session_state["word_dictionary"]
        idx_to_word = {v: k for k, v in word_to_idx.items()}
        vocab_size = len(word_to_idx)
        
        eval_model = GenuineTransformerBrain(vocab_size=vocab_size, embedding_dim=64, hidden_dim=128, output_len=30)
        eval_model.load_state_dict(st.session_state["trained_transformer_weights"])
        eval_model.eval()
        
        st.markdown("---")
        st.subheader("💡 Challenge the Attention Matrices")
        
        user_input_keywords = st.text_input(
            label="Type context tokens here (Simulating visual tokens):",
            value="a kitchen with a cat"
        )
        
        ui_temp = st.slider("Inference Generation Temperature:", min_value=0.4, max_value=1.8, value=1.2, step=0.1)
        
        if st.button("🔮 Evaluate Attention Pass"):
            cleaned_input = user_input_keywords.lower().replace(".", "").replace(",", "").replace("!", "").replace("?", "")
            input_tokens = cleaned_input.split()[:15]
            input_indices = [word_to_idx.get(token, 0) for token in input_tokens]
            input_indices += [0] * (15 - len(input_indices))
            
            input_tensor = torch.tensor([input_indices], dtype=torch.long)
            
            with torch.no_grad():
                logits_output = eval_model(input_tensor)
                logits_output = logits_output.squeeze(0)
            
            reconstructed_words = []
            
            for position in range(30):
                slot_logits = logits_output[position] / ui_temp
                probabilities = torch.softmax(slot_logits, dim=-1)
                token_id = torch.multinomial(probabilities, 1).item()
                
                if token_id == 0 or token_id == word_to_idx.get("<PAD>", 0):
                    continue
                    
                word = idx_to_word.get(token_id, "???")
                
                if len(reconstructed_words) > 0 and word == reconstructed_words[-1]:
                    continue
                    
                reconstructed_words.append(word)
                
            final_generated_text = " ".join(reconstructed_words)
            
            st.subheader("📡 Attention Layer Decoded Output:")
            if final_generated_text.strip() == "":
                st.info("The transformer returned an empty sequence. Try testing with words found in your data!")
            else:
                st.info(f"✨ **Transformer Output:** {final_generated_text}")