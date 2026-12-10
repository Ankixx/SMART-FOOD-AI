import 'package:flutter/material.dart';

import '../core/copilot_controller.dart';
import '../core/theme.dart';
import 'common_widgets.dart';

class CopilotOverlay extends StatefulWidget {
  final CopilotController controller;
  final Widget child;
  final double fabBottomOffset;

  const CopilotOverlay({
    super.key,
    required this.controller,
    required this.child,
    this.fabBottomOffset = 92,
  });

  @override
  State<CopilotOverlay> createState() => _CopilotOverlayState();
}

class _CopilotOverlayState extends State<CopilotOverlay> {
  final _inputCtrl = TextEditingController();
  final _scrollCtrl = ScrollController();
  double _dragDeltaX = 0;

  @override
  void dispose() {
    _inputCtrl.dispose();
    _scrollCtrl.dispose();
    super.dispose();
  }

  void _send([String? preset]) {
    final text = preset ?? _inputCtrl.text;
    if (text.trim().isEmpty) return;
    if (preset == null) _inputCtrl.clear();
    widget.controller.sendMessage(text).then((_) {
      if (_scrollCtrl.hasClients) {
        _scrollCtrl.animateTo(
          _scrollCtrl.position.maxScrollExtent + 120,
          duration: const Duration(milliseconds: 220),
          curve: Curves.easeOut,
        );
      }
    });
  }

  @override
  Widget build(BuildContext context) {
    return AnimatedBuilder(
      animation: widget.controller,
      builder: (context, _) {
        final isOpen = widget.controller.isOpen;
        final size = MediaQuery.of(context).size;
        final isTablet = size.width >= 680;
        final panelWidth = isTablet ? 420.0 : size.width * 0.90;

        return Stack(
          children: [
            widget.child,
            if (!isOpen)
              Positioned(
                right: 14,
                bottom: widget.fabBottomOffset,
                child: SafeArea(
                  child: FloatingActionButton.small(
                    heroTag: 'smartfood_copilot_fab',
                    backgroundColor: SmartFoodTheme.primaryEmerald,
                    foregroundColor: Colors.white,
                    tooltip: 'SmartFood Copilot',
                    onPressed: () => widget.controller.open(),
                    child: const Icon(Icons.auto_awesome_rounded, size: 20),
                  ),
                ),
              ),
            if (isOpen) ...[
              Positioned.fill(
                child: GestureDetector(
                  onTap: widget.controller.minimize,
                  child: AnimatedContainer(
                    duration: const Duration(milliseconds: 200),
                    color: Colors.black.withValues(alpha: 0.42),
                  ),
                ),
              ),
              AnimatedPositioned(
                duration: const Duration(milliseconds: 240),
                curve: Curves.easeOutCubic,
                top: 0,
                bottom: 0,
                right: _dragDeltaX < 0 ? 0 : -_dragDeltaX,
                width: panelWidth,
                child: GestureDetector(
                  onHorizontalDragUpdate: (details) {
                    if (details.delta.dx > 0 || _dragDeltaX > 0) {
                      setState(() => _dragDeltaX = (_dragDeltaX + details.delta.dx).clamp(0, panelWidth));
                    }
                  },
                  onHorizontalDragEnd: (details) {
                    if (_dragDeltaX > panelWidth * 0.28 || (details.primaryVelocity ?? 0) > 450) {
                      setState(() => _dragDeltaX = 0);
                      widget.controller.minimize();
                    } else {
                      setState(() => _dragDeltaX = 0);
                    }
                  },
                  child: Material(
                    elevation: 16,
                    color: Theme.of(context).scaffoldBackgroundColor,
                    borderRadius: const BorderRadius.horizontal(left: Radius.circular(24)),
                    clipBehavior: Clip.antiAlias,
                    child: SafeArea(
                      child: Padding(
                        padding: EdgeInsets.only(bottom: MediaQuery.of(context).viewInsets.bottom),
                        child: Column(
                          children: [
                            _buildHeader(context),
                            const Divider(height: 1),
                            Expanded(child: _buildMessageList(context)),
                            _buildSuggestedChips(context),
                            _buildInputBar(context),
                          ],
                        ),
                      ),
                    ),
                  ),
                ),
              ),
            ],
          ],
        );
      },
    );
  }

  Widget _buildHeader(BuildContext context) {
    final ctx = widget.controller.contextInfo;
    return Container(
      padding: const EdgeInsets.fromLTRB(16, 12, 8, 12),
      color: Theme.of(context).cardTheme.color,
      child: Row(
        children: [
          Container(
            padding: const EdgeInsets.all(8),
            decoration: BoxDecoration(
              color: SmartFoodTheme.primaryEmerald.withValues(alpha: 0.14),
              borderRadius: BorderRadius.circular(12),
            ),
            child: const Icon(Icons.auto_awesome_rounded, color: SmartFoodTheme.primaryEmerald, size: 20),
          ),
          const SizedBox(width: 10),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                const Text('SmartFood Copilot', style: TextStyle(fontWeight: FontWeight.w700, fontSize: 16)),
                Text(
                  'Context: ${ctx.label}',
                  style: Theme.of(context).textTheme.bodySmall?.copyWith(color: SmartFoodTheme.secondaryText),
                  maxLines: 1,
                  overflow: TextOverflow.ellipsis,
                ),
              ],
            ),
          ),
          IconButton(
            tooltip: 'New conversation',
            icon: const Icon(Icons.add_comment_outlined, size: 20),
            onPressed: widget.controller.newConversation,
          ),
          IconButton(
            tooltip: 'Clear chat',
            icon: const Icon(Icons.delete_sweep_outlined, size: 20),
            onPressed: widget.controller.clearConversation,
          ),
          IconButton(
            tooltip: 'Minimize',
            icon: const Icon(Icons.remove_rounded, size: 22),
            onPressed: widget.controller.minimize,
          ),
          IconButton(
            tooltip: 'Close',
            icon: const Icon(Icons.close_rounded, size: 22),
            onPressed: widget.controller.close,
          ),
        ],
      ),
    );
  }

  Widget _buildMessageList(BuildContext context) {
    final msgs = widget.controller.messages;
    if (msgs.isEmpty) {
      return Center(
        child: Padding(
          padding: const EdgeInsets.all(24),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              const Icon(Icons.psychology_alt_rounded, size: 42, color: SmartFoodTheme.secondaryTeal),
              const SizedBox(height: 12),
              const Text(
                'Ask SmartFood Copilot',
                style: TextStyle(fontWeight: FontWeight.w700, fontSize: 16),
              ),
              const SizedBox(height: 6),
              Text(
                'Grounded in your scanned label, ingredient knowledge base, ML predictions, and approved profile.',
                textAlign: TextAlign.center,
                style: Theme.of(context).textTheme.bodySmall?.copyWith(color: SmartFoodTheme.secondaryText),
              ),
            ],
          ),
        ),
      );
    }

    return ListView.builder(
      controller: _scrollCtrl,
      padding: const EdgeInsets.all(14),
      itemCount: msgs.length + (widget.controller.isSending ? 1 : 0),
      itemBuilder: (context, index) {
        if (index == msgs.length) {
          return const Align(
            alignment: Alignment.centerLeft,
            child: Padding(
              padding: EdgeInsets.symmetric(vertical: 8),
              child: Row(
                mainAxisSize: MainAxisSize.min,
                children: [
                  SizedBox(width: 16, height: 16, child: CircularProgressIndicator(strokeWidth: 2)),
                  SizedBox(width: 10),
                  Text('Analyzing grounded data...'),
                ],
              ),
            ),
          );
        }

        final m = msgs[index];
        final scheme = Theme.of(context).colorScheme;
        final bg = m.isUser
            ? scheme.primary
            : (m.isError ? SmartFoodTheme.dangerRed.withValues(alpha: 0.12) : Theme.of(context).cardTheme.color);
        final fg = m.isUser
            ? scheme.onPrimary
            : (m.isError ? SmartFoodTheme.dangerRed : scheme.onSurface);

        return Align(
          alignment: m.isUser ? Alignment.centerRight : Alignment.centerLeft,
          child: Container(
            margin: const EdgeInsets.only(bottom: 10),
            padding: const EdgeInsets.all(12),
            constraints: const BoxConstraints(maxWidth: 320),
            decoration: BoxDecoration(
              color: bg,
              borderRadius: BorderRadius.circular(16),
              border: m.isUser ? null : Border.all(color: scheme.outlineVariant.withValues(alpha: 0.45)),
            ),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                if (m.verdict != null && !m.isUser) ...[
                  VerdictBadge(verdict: m.verdict!),
                  const SizedBox(height: 6),
                ],
                Text(m.text, style: TextStyle(color: fg, height: 1.35)),
                if (m.isError) ...[
                  const SizedBox(height: 6),
                  TextButton.icon(
                    onPressed: widget.controller.retryLast,
                    icon: const Icon(Icons.refresh, size: 16),
                    label: const Text('Retry'),
                  ),
                ],
              ],
            ),
          ),
        );
      },
    );
  }

  Widget _buildSuggestedChips(BuildContext context) {
    final chips = widget.controller.suggestedQuestions;
    return SizedBox(
      height: 44,
      child: ListView.separated(
        scrollDirection: Axis.horizontal,
        padding: const EdgeInsets.symmetric(horizontal: 12),
        itemCount: chips.length,
        separatorBuilder: (_, __) => const SizedBox(width: 8),
        itemBuilder: (_, i) => ActionChip(
          label: Text(chips[i], style: const TextStyle(fontSize: 12)),
          onPressed: widget.controller.isSending ? null : () => _send(chips[i]),
        ),
      ),
    );
  }

  Widget _buildInputBar(BuildContext context) {
    return Container(
      padding: const EdgeInsets.fromLTRB(12, 8, 12, 12),
      child: Row(
        children: [
          Expanded(
            child: TextField(
              controller: _inputCtrl,
              textInputAction: TextInputAction.send,
              onSubmitted: (_) => _send(),
              decoration: const InputDecoration(
                hintText: 'Ask about ingredients, additives, or suitability...',
                isDense: true,
              ),
            ),
          ),
          const SizedBox(width: 8),
          IconButton.filled(
            onPressed: widget.controller.isSending ? null : () => _send(),
            icon: const Icon(Icons.send_rounded),
          ),
        ],
      ),
    );
  }
}
