// 聊天功能的核心逻辑
const chatMessages = document.getElementById('chat-messages');
const userInput = document.getElementById('user-input');
const sendButton = document.getElementById('send-button');
const loginContainer = document.getElementById('login-container');
const chatContainer = document.getElementById('chat-container');
const usernameInput = document.getElementById('username-input');
const loginButton = document.getElementById('login-button');
const logoutButton = document.getElementById('logout-button');
const currentUserSpan = document.getElementById('current-user');
const uploadButton = document.getElementById('upload-button');
const imageUpload = document.getElementById('image-upload');

// 当前登录用户信息
let currentUser = {
    name: '',
    id: ''
};

// 存储当前选中的图片 (全局变量)
let currentImage = null;

// 初始化页面
function init() {
    loginButton.addEventListener('click', handleLogin);
    usernameInput.addEventListener('keydown', (e) => {
        if (e.key === 'Enter') handleLogin();
    });
    logoutButton.addEventListener('click', handleLogout);
    
    sendButton.addEventListener('click', sendMessage);
    userInput.addEventListener('keydown', handleKeyDown);
    
    uploadButton.addEventListener('click', () => imageUpload.click());
    imageUpload.addEventListener('change', handleImageUpload);
    
    userInput.addEventListener('input', adjustTextareaHeight);
    
    checkSavedLogin();
}

// 处理回车键发送消息
function handleKeyDown(event) {
    if (event.key === 'Enter' && !event.shiftKey) {
        event.preventDefault();
        sendMessage();
    }
}

// 自动调整文本区域高度
function adjustTextareaHeight() {
    userInput.style.height = 'auto';
    userInput.style.height = Math.min(userInput.scrollHeight, 120) + 'px';
}

// === [核心修改 1] 处理图片上传 ===
function handleImageUpload(event) {
    const file = event.target.files[0];
    if (!file) {
        console.log("未选择文件");
        return;
    }
    
    // 验证文件类型
    if (!file.type.startsWith('image/')) {
        alert('请选择图片文件');
        return;
    }
    
    // 验证文件大小（限制为10MB）
    if (file.size > 10 * 1024 * 1024) {
        alert('图片大小不能超过10MB');
        return;
    }
    
    // 更新全局变量
    currentImage = file;
    console.log("图片已选择:", currentImage.name); // 调试日志
    
    // 显示预览
    const preview = document.createElement('div');
    preview.className = 'image-preview';
    preview.innerHTML = `
        <div style="position: relative; display: inline-block;">
            <img src="${URL.createObjectURL(file)}" class="preview-image" alt="预览图片" style="max-height: 100px; border-radius: 4px; border: 1px solid #ddd;">
            <span class="preview-close" style="position: absolute; top: -5px; right: -5px; background: red; color: white; border-radius: 50%; width: 20px; height: 20px; text-align: center; line-height: 20px; cursor: pointer;">&times;</span>
        </div>`;
    
    // 移除旧预览
    const oldPreview = document.querySelector('.image-preview');
    if (oldPreview) oldPreview.remove();
    
    // 添加到输入框上方
    const inputControls = document.querySelector('.input-controls');
    inputControls.insertBefore(preview, userInput);

    // 绑定删除按钮事件
    preview.querySelector('.preview-close').addEventListener('click', (e) => {
        e.stopPropagation();
        clearCurrentImage();
    });
}

// === [核心修改 2] 清除图片状态 ===
function clearCurrentImage() {
    console.log("清除当前图片状态");
    currentImage = null;
    
    // 移除 DOM 预览
    const preview = document.querySelector('.image-preview');
    if (preview) preview.remove();
    
    // 关键：重置 input 的 value，否则无法连续上传同一张图片
    if (imageUpload) imageUpload.value = ''; 
}

// === [核心修改 3] 发送消息逻辑 ===
async function sendMessage() {
    const message = userInput.value.trim();
    
    // 调试日志：检查发送时的状态
    console.log("尝试发送消息...");
    console.log("当前文本:", message);
    console.log("当前图片对象:", currentImage);

    if (!message && !currentImage) {
        console.log("内容为空，不发送");
        return;
    }
    
    const token = localStorage.getItem('authToken');
    if (!token) {
        alert('请先登录');
        handleLogout();
        return;
    }
    
    // UI 显示逻辑
    if (currentImage) {
        displayUserMessage(`<img src="${URL.createObjectURL(currentImage)}" class="uploaded-image" alt="用户上传的图片">`);
        if (message) displayUserMessage(escapeHtml(message));
    } else {
        displayUserMessage(escapeHtml(message));
    }
    
    // 清空输入
    userInput.value = '';
    adjustTextareaHeight();
    const imageToSend = currentImage; // 暂存图片对象用于发送
    clearCurrentImage(); // 立即清除状态
    
    // 显示加载中
    const typingIndicator = displayTypingIndicator();
    
    try {
        let response;

        // 根据是否有图片，决定调用哪个接口
        if (imageToSend) {
            console.log(">>> 路由: 发送图片接口 (/api/chat-with-image)");
            const formData = new FormData();
            formData.append('image', imageToSend);
            formData.append('message', message); // 即使为空字符串也要传
            
            response = await fetch('/api/chat-with-image', {
                method: 'POST',
                headers: {
                    'Authorization': `Bearer ${token}`
                    // 注意：fetch 会自动设置 Content-Type 为 multipart/form-data，不要手动设置
                },
                body: formData
            });

        } else {
            console.log(">>> 路由: 发送纯文本接口 (/api/chat)");
            response = await fetch('/api/chat', {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json',
                    'Authorization': `Bearer ${token}`
                },
                body: JSON.stringify({ message: message })
            });
        }

        if (response.status === 401) {
            chatMessages.removeChild(typingIndicator);
            handleAuthExpired();
            return;
        }

        const responseData = await response.json();

        // 移除加载动画
        chatMessages.removeChild(typingIndicator);
        
        if (responseData.success) {
            displayBotMessage(responseData.message);
        } else {
            displayBotMessage(`错误: ${responseData.message}`);
        }

    } catch (error) {
        console.error('发送请求失败:', error);
        if (chatMessages.contains(typingIndicator)) {
            chatMessages.removeChild(typingIndicator);
        }
        displayBotMessage('抱歉，网络请求失败，请检查控制台日志。');
    }
}

// 显示用户消息
function displayUserMessage(content) {
    const messageElement = document.createElement('div');
    messageElement.className = 'message user-message';
    messageElement.innerHTML = `<div class="message-content"><p>${content}</p></div>`;
    chatMessages.appendChild(messageElement);
    scrollToBottom();
}

// 打字机效果
function typeWriter(element, text, speed = 20) {
    let i = 0;
    const cursor = document.createElement('span');
    cursor.className = 'typing-cursor';
    cursor.innerHTML = '|';
    element.appendChild(cursor);

    function type() {
        if (i < text.length) {
            cursor.before(text.charAt(i));
            i++;
            scrollToBottom();
            // 遇到换行符或长段落稍微停顿
            const delay = (text.charAt(i-1) === '\n') ? 100 : speed;
            setTimeout(type, delay);
        } else {
            cursor.remove();
        }
    }
    type();
}

// 显示机器人消息
// 修改 safe_checker/frontend/script.js 中的 displayBotMessage 函数

function displayBotMessage(message) {
    const messageElement = document.createElement('div');
    messageElement.className = 'message bot-message';
    
    const contentDiv = document.createElement('div');
    contentDiv.className = 'message-content';
    
    // === 关键修改：支持 Markdown 渲染 ===
    // 检查是否引入了 marked 库
    if (typeof marked !== 'undefined') {
        // 配置 marked (可选: 允许换行)
        marked.setOptions({
            breaks: true,  // 允许回车换行
            gfm: true      // 启用 GitHub 风格 Markdown
        });
        
        // 将 Markdown 转换为 HTML
        const htmlContent = marked.parse(message);
        contentDiv.innerHTML = htmlContent;
    } else {
        // 如果没有 marked 库，回退到纯文本显示
        contentDiv.style.whiteSpace = 'pre-wrap';
        contentDiv.textContent = message;
    }
    
    messageElement.appendChild(contentDiv);
    chatMessages.appendChild(messageElement);
    
    // 滚动到底部
    scrollToBottom();
}

// 显示正在输入
function displayTypingIndicator() {
    const indicator = document.createElement('div');
    indicator.className = 'message bot-message typing-indicator';
    indicator.innerHTML = `
        <div class="message-content">
            <div class="typing-dots">
                <span></span><span></span><span></span>
            </div>
        </div>`;
    chatMessages.appendChild(indicator);
    scrollToBottom();
    return indicator;
}

function scrollToBottom() {
    chatMessages.scrollTop = chatMessages.scrollHeight;
}

function escapeHtml(text) {
    if (!text) return text;
    return text
        .replace(/&/g, "&amp;")
        .replace(/</g, "&lt;")
        .replace(/>/g, "&gt;")
        .replace(/"/g, "&quot;")
        .replace(/'/g, "&#039;");
}

// 登录处理
async function handleLogin() {
    const username = usernameInput.value.trim();
    if (!username) return alert('请输入用户名');
    
    try {
        const response = await fetch('/api/login', {
            method: 'POST',
            headers: {'Content-Type': 'application/json'},
            body: JSON.stringify({ username: username })
        });
        const data = await response.json();
        
        if (data.success) {
            currentUser = { name: data.user_name, id: data.user_id };
            localStorage.setItem('authToken', data.token);
            localStorage.setItem('userInfo', JSON.stringify(currentUser));
            currentUserSpan.textContent = username;
            loginContainer.style.display = 'none';
            chatContainer.style.display = 'flex';
            usernameInput.value = '';
            chatMessages.innerHTML = '';
            displayBotMessage(`欢迎你，${username}！请上传施工现场图片，我会为你分析安全隐患。`);
        } else {
            alert(data.message);
        }
    } catch (error) {
        console.error('登录错误:', error);
        alert('登录失败');
    }
}

function handleLogout() {
    clearSavedLogin();
    showLoginView();
}

function clearSavedLogin() {
    localStorage.removeItem('authToken');
    localStorage.removeItem('userInfo');
    currentUser = { name: '', id: '' };
    clearCurrentImage();
}

function showLoginView() {
    currentUserSpan.textContent = '';
    chatContainer.style.display = 'none';
    loginContainer.style.display = 'flex';
    chatMessages.innerHTML = '';
}

function showChatView(user) {
    currentUser = user;
    currentUserSpan.textContent = user.name || '';
    loginContainer.style.display = 'none';
    chatContainer.style.display = 'flex';
}

function handleAuthExpired() {
    clearSavedLogin();
    showLoginView();
    alert('登录已过期，请重新登录');
}

async function checkSavedLogin() {
    const savedUserInfo = localStorage.getItem('userInfo');
    const token = localStorage.getItem('authToken');
    if (!savedUserInfo || !token) {
        clearSavedLogin();
        showLoginView();
        return;
    }

    try {
        const cachedUser = JSON.parse(savedUserInfo);
        const response = await fetch('/api/me', {
            headers: {
                'Authorization': `Bearer ${token}`
            }
        });

        if (response.status === 401) {
            clearSavedLogin();
            showLoginView();
            return;
        }

        const data = await response.json();
        if (!data.success) {
            clearSavedLogin();
            showLoginView();
            return;
        }

        const user = {
            name: data.user_name || cachedUser.name || '',
            id: data.user_id || cachedUser.id || ''
        };
        localStorage.setItem('userInfo', JSON.stringify(user));
        showChatView(user);
    } catch (e) {
        clearSavedLogin();
        showLoginView();
    }
}

init();
