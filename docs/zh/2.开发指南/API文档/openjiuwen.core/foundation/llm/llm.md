# openjiuwen.core.foundation.llm

`openjiuwen.core.foundation.llm` 是 openJiuwen 中统一的**大模型调用与管理模块**，负责：

- 提供 `Model` 统一调用入口，根据 `client_provider` 选择协议实现（OpenAI 兼容或 Anthropic），`api_mode="responses"` 时使用 OpenAI Responses API；
- 定义 `BaseModelClient` 抽象基类及 `OpenAIModelClient`、`ResponsesModelClient`、`AnthropicModelClient` 实现；旧厂商名是别名，见[LLM 协议收敛](../../../基础功能/LLM协议收敛.md)；
- 提供独立的轻量 `JevSystemOneClient`，用于 System One 类型化评估；
- 提供模型请求/客户端配置（`ModelRequestConfig`、`ModelClientConfig`）及消息、流式块、工具调用等 Schema；
- 提供输出解析器抽象（`BaseOutputParser`）及 `JsonOutputParser`实现。

---

## Jev System One 类型化评估

`JevSystemOneClient` 直接调用 `POST /v1/systemone`。System One 接收共享的 `state`，以及 `NoulQuestion`、`ChoiceQuestion` 或 `ScoreQuestion` 类型化问题，并返回对应的类型化答案。由于它不是“消息输入、AssistantMessage 输出”的聊天协议，因此客户端直接实例化，不通过 `Model`、`ModelClientConfig` 或模型客户端注册表选择。

```python
import os

from openjiuwen.core.foundation.llm.system_one import JevSystemOneClient, NoulQuestion


async def evaluate_request():
    async with JevSystemOneClient(api_key=os.environ["TYPESAFE_API_KEY"]) as client:
        response = await client.system_one(
            state="I was charged twice. Please help.",
            questions={
                "needs_refund": NoulQuestion(
                    instructions="Is the customer asking for a refund?",
                )
            },
        )
        return response.answers["needs_refund"]
```

默认端点为 TypeSafe（`https://api.typesafe.ai`），默认模型别名为 `jev-latest`。如需使用 OpenRouter 的 TypeSafe 兼容路由，设置 `api_base="https://openrouter.ai/api"`、`model_name="typesafe/jev-1.13"` 并提供 OpenRouter API key。客户端会对官方文档要求的 `429` 和 `529` 响应进行退避重试。

`endpoint_path` 默认 `/v1/systemone`，直接追加到 `api_base`，不隐式改写地址前缀。同一类型化客户端也支持 OpenRouter Decisions：设置 `api_base="https://openrouter.ai/api/alpha"`、`endpoint_path="/decisions"`。如果已有 TypeSafe base 以 `/v1` 结尾，设置 `endpoint_path="/systemone"`。该参数只能是绝对路径，不能包含源站、查询参数或片段。

响应采用严格类型解析，布尔值或字符串概率会被拒绝，不会先转换成数字。候选集合、概率分布和置信度阈值仍由调用方校验。使用共享任务 deadline 的应用可设置 `max_retries=0`，在 `system_one` 外统一实施有限重试和总预算，避免嵌套重试。注入的 HTTP 客户端始终由调用方负责关闭。

---

## class openjiuwen.core.foundation.llm.model.Model

```
class openjiuwen.core.foundation.llm.model.Model(model_client_config: ModelClientConfig, model_config: ModelRequestConfig = None)
```

统一的 LLM 调用入口：根据 `model_client_config.client_provider` 从注册表选择 ModelClient 实现并创建实例，将 `invoke`、`stream` 委托给该 ModelClient。

**参数**：

* **model_client_config**(ModelClientConfig)：客户端配置（api_key、api_base、client_provider、client_id 等）。若为 `None`，抛出 `JiuWenBaseException`。
* **model_config**(ModelRequestConfig，可选)：模型请求参数（model_name、temperature、top_p、max_tokens、stop 等）。默认值：`None`。

### async invoke(messages: Union[str, List[BaseMessage], List[dict]], *, tools: Union[List[ToolInfo], List[dict], None] = None, temperature: Optional[float] = None, top_p: Optional[float] = None, max_tokens: Optional[int] = None, stop: Union[Optional[str], None] = None, model: str = None, output_parser: Optional[BaseOutputParser] = None, timeout: float = None, **kwargs) -> AssistantMessage

异步调用 LLM，返回完整助手消息。

**参数**：

* **messages**(Union[str, List[BaseMessage], List[dict]])：输入内容；可为单字符串、BaseMessage 列表或已序列化的 dict 列表。
* **tools**(Union[List[ToolInfo], List[dict], None]，可选)：工具列表。默认值：`None`。
* **temperature**(float，可选)：采样温度，控制模型输出的随机性。取值范围为[0, 1]。默认值：`None`，使用 model_config 中的值。
* **top_p**(float，可选)：top_p 采样参数。取值范围为[0, 1]。默认值：`None`。
* **max_tokens**(int，可选)：最大生成 token 数。默认值：`None`。
* **stop**(str，可选)：停止序列。默认值：`None`。
* **model**(str，可选)：模型名，优先于 model_config 中的 model_name。默认值：`None`。
* **output_parser**(BaseOutputParser，可选)：输出解析器，用于解析模型返回的内容。默认值：`None`。
* **timeout**(float，可选)：请求超时，单位：秒。默认值：`None`。
* **kwargs**：可变参数，透传给 ModelClient。

**返回**：

**AssistantMessage**，助手回复消息，包含 content、tool_calls、usage_metadata 等字段信息。

**异常**：

* **BaseError**：异常，当配置错误或模型调用失败时抛出。

**样例**：

```python
>>> import os
>>> import asyncio
>>> from openjiuwen.core.foundation.llm import (
>>>     Model,
>>>     ModelRequestConfig,
>>>     ModelClientConfig,
>>>     UserMessage,
>>>     AssistantMessage,
>>> )
>>> 
>>> async def demo_invoke():
>>>     # 1. 构造配置与 Model
>>>     model_config = ModelRequestConfig(
>>>         model_name="your_model_name",
>>>         temperature=0.7,
>>>         max_tokens=1024,
>>>     )
>>>     client_config = ModelClientConfig(
>>>         client_id="my_llm",
>>>         client_provider="OpenAI",
>>>         api_key=os.getenv("OPENAI_API_KEY", "your_api_key"),
>>>         api_base=os.getenv("OPENAI_API_BASE", "your_api_base"),
>>>     )
>>>     model = Model(model_client_config=client_config, model_config=model_config)
>>> 
>>>     # 2. 字符串输入调用
>>>     response: AssistantMessage = await model.invoke("你好，请用一句话介绍你自己。")
>>>     print(response.content)
>>> 
>>> asyncio.run(demo_invoke())
你好！我是一个AI助手，可以帮助你解答问题和完成各种任务。
```

### async stream(messages: Union[str, List[BaseMessage], List[dict]], *, tools: Union[List[ToolInfo], List[dict], None] = None, temperature: Optional[float] = None, top_p: Optional[float] = None, max_tokens: Optional[int] = None, stop: Union[Optional[str], None] = None, model: str = None, output_parser: Optional[BaseOutputParser] = None, timeout: float = None, stream_events: bool = False, **kwargs) -> AsyncIterator[AssistantMessageChunk]

异步流式调用 LLM，逐块返回助手消息。

**参数**：

* **messages**(Union[str, List[BaseMessage], List[dict]])：输入内容；可为单字符串、BaseMessage 列表或已序列化的 dict 列表。
* **tools**(Union[List[ToolInfo], List[dict], None]，可选)：工具列表。默认值：`None`。
* **temperature**(float，可选)：采样温度，控制模型输出的随机性。取值范围为[0, 1]。默认值：`None`，使用 model_config 中的值。
* **top_p**(float，可选)：top_p 采样参数。取值范围为[0, 1]。默认值：`None`。
* **max_tokens**(int，可选)：最大生成 token 数。默认值：`None`。
* **stop**(str，可选)：停止序列。默认值：`None`。
* **model**(str，可选)：模型名，优先于 model_config 中的 model_name。默认值：`None`。
* **output_parser**(BaseOutputParser，可选)：输出解析器，用于解析模型返回的内容。默认值：`None`。
* **timeout**(float，可选)：请求超时，单位：秒。默认值：`None`。
* **stream_events**(bool，可选)：为 `True` 时，块还会在 `AssistantMessageChunk.stream_events` 中携带类型化更新（`ModelStreamEvent`），并会出现只含更新的块。统计输出块或为其计时的代码（如首个 token、转发的块数）必须跳过这类块（`carries_only_stream_events()`）。仅 OpenAI Responses API 模式支持：`ResponsesModelClient`、`OpenAIAccountModelClient`，以及 `api_mode="responses"` 的 `OpenAIModelClient`（它将调用交给 `ResponsesModelClient`）。对其他客户端，`Model.stream` 会丢弃该参数，并为每个模型记录一条警告。该参数从不发送给 provider；为 `False` 时块保持不变。默认值：`False`。
* **kwargs**：可变参数，透传给 ModelClient。

**返回**：

**AsyncIterator[AssistantMessageChunk]**，异步迭代器，每次 yield 一个 `AssistantMessageChunk`。

**异常**：

* **BaseError**：异常，当配置错误或模型调用失败时抛出。

**样例**：

```python
```python
>>> import os
>>> import asyncio
>>> from openjiuwen.core.foundation.llm import (
>>>     Model,
>>>     ModelRequestConfig,
>>>     ModelClientConfig,
>>>     UserMessage,
>>>     AssistantMessage,
>>> )
>>> 
>>> async def demo_stream():
>>>     # 1. 构造配置与 Model
>>>     model_config = ModelRequestConfig(
>>>         model_name="your_model_name",
>>>         temperature=0.7,
>>>         max_tokens=1024,
>>>     )
>>>     client_config = ModelClientConfig(
>>>         client_id="my_llm",
>>>         client_provider="OpenAI",
>>>         api_key=os.getenv("OPENAI_API_KEY", "your_api_key"),
>>>         api_base=os.getenv("OPENAI_API_BASE", "your_api_base"),
>>>     )
>>>     model = Model(model_client_config=client_config, model_config=model_config)
>>> 
>>>     # 2. 字符串输入调用
>>>     response: AssistantMessage = await model.stream("你好")
>>>     print(response.content)
>>> 
>>> asyncio.run(demo_stream())
你好
！有什么
我可以帮你的
吗？```
```

### async generate_image(...) -> ImageGenerationResponse

生成图像（文本生图或图生图）。**注意**：仅在 `client_provider="DashScope"` 或 `endpoint_profile="dashscope"` 时可用，由 `OpenAIModelClient` 实现（`api_mode="responses"` 时由 `ResponsesModelClient` 实现）。

### async generate_speech(...) -> AudioGenerationResponse

生成语音（文本转语音）。**注意**：仅在 DashScope 别名 / `endpoint_profile="dashscope"` 时可用。

### async generate_video(...) -> VideoGenerationResponse

生成视频（文本生视频或图生视频）。**注意**：仅在 DashScope 别名 / `endpoint_profile="dashscope"` 时可用。

---

## class openjiuwen.core.foundation.llm.model_clients.base_model_client.BaseModelClient

```
class openjiuwen.core.foundation.llm.model_clients.base_model_client.BaseModelClient(model_config: ModelRequestConfig, model_client_config: ModelClientConfig)
```

大模型客户端抽象基类，所有 ModelClient 实现需继承此类并实现 `invoke`、`stream` 等抽象方法；提供消息/工具转 dict、请求参数构建等辅助方法。开发者可基于此类扩展自定义的模型客户端。

**参数**：

* **model_config**(ModelRequestConfig)：模型请求参数（temperature、top_p、model_name 等）。
* **model_client_config**(ModelClientConfig)：客户端配置（api_key、api_base、timeout、verify_ssl、ssl_cert 等）。

### abstractmethod async invoke(messages: Union[str, List[BaseMessage], List[dict]], *, tools: Union[List[ToolInfo], List[dict], None] = None, temperature: Optional[float] = None, top_p: Optional[float] = None, model: str = None, max_tokens: Optional[int] = None, stop: Union[Optional[str], None] = None, output_parser: Optional[BaseOutputParser] = None, timeout: float = None, **kwargs) -> AssistantMessage

异步调用 LLM，返回单条完整助手消息。子类必须实现此方法。

**参数**：

* **messages**(Union[str, List[BaseMessage], List[dict]])：输入内容；可为单字符串、BaseMessage 列表或已序列化的 dict 列表。
* **tools**(Union[List[ToolInfo], List[dict], None]，可选)：工具列表。默认值：`None`。
* **temperature**(float，可选)：采样温度，控制模型输出的随机性。取值范围为[0, 1]。默认值：`None`，使用 model_config 中的值。
* **top_p**(float，可选)：top_p 采样参数。取值范围为[0, 1]。默认值：`None`。
* **max_tokens**(int，可选)：最大生成 token 数。默认值：`None`。
* **stop**(str，可选)：停止序列。默认值：`None`。
* **model**(str，可选)：模型名，优先于 model_config 中的 model_name。默认值：`None`。
* **output_parser**(BaseOutputParser，可选)：输出解析器，用于解析模型返回的内容。默认值：`None`。
* **timeout**(float，可选)：请求超时，单位：秒。默认值：`None`。
* **kwargs**：可变参数，透传给 ModelClient。

**返回**：

**AssistantMessage**，模型响应消息。

### abstractmethod async stream(messages: Union[str, List[BaseMessage], List[dict]], *, tools: Union[List[ToolInfo], List[dict], None] = None, temperature: Optional[float] = None, top_p: Optional[float] = None, model: str = None, max_tokens: Optional[int] = None, stop: Union[Optional[str], None] = None, output_parser: Optional[BaseOutputParser] = None, timeout: float = None, **kwargs) -> AsyncIterator[AssistantMessageChunk]

异步流式调用 LLM，逐块返回助手消息。子类必须实现此方法。

**参数**：

* **messages**(Union[str, List[BaseMessage], List[dict]])：输入内容；可为单字符串、BaseMessage 列表或已序列化的 dict 列表。
* **tools**(Union[List[ToolInfo], List[dict], None]，可选)：工具列表。默认值：`None`。
* **temperature**(float，可选)：采样温度，控制模型输出的随机性。取值范围为[0, 1]。默认值：`None`，使用 model_config 中的值。
* **top_p**(float，可选)：top_p 采样参数。取值范围为[0, 1]。默认值：`None`。
* **max_tokens**(int，可选)：最大生成 token 数。默认值：`None`。
* **stop**(str，可选)：停止序列。默认值：`None`。
* **model**(str，可选)：模型名，优先于 model_config 中的 model_name。默认值：`None`。
* **output_parser**(BaseOutputParser，可选)：输出解析器，用于解析模型返回的内容。默认值：`None`。
* **timeout**(float，可选)：请求超时，单位：秒。默认值：`None`。
* **kwargs**：可变参数，透传给 ModelClient。

**返回**：

**AsyncIterator[AssistantMessageChunk]**，流式响应块的异步迭代器。

---

## class openjiuwen.core.foundation.llm.model_clients.openai_model_client.OpenAIModelClient

```
class openjiuwen.core.foundation.llm.model_clients.openai_model_client.OpenAIModelClient(model_config: ModelRequestConfig, model_client_config: ModelClientConfig)
```

继承 `BaseModelClient`，对接兼容OpenAI格式的API，使用 `ModelClientConfig` 的 api_key、api_base、timeout、verify_ssl、ssl_cert 等；实现 `invoke`、`stream`，支持 tool_calls、output_parser。

该客户端维护进程级的长连接 HTTP 客户端缓存，按 `api_key`、`api_base`、`verify_ssl`、`ssl_cert` 分桶（Responses 模式下每个事件循环各一个），调用之间复用连接。可通过 `connection_key` 计算连接标识，通过 `aclose` / `aclose_connections` 关闭缓存的客户端；其他事件循环的 Responses 客户端会被丢弃，而不是关闭。设置 `use_shared_llm_http_client=False` 时，每次调用新建客户端并在调用结束后关闭。

**参数**：

* **model_config**(ModelRequestConfig)：模型请求参数。
* **model_client_config**(ModelClientConfig)：客户端配置。

---

## class openjiuwen.core.foundation.llm.model_clients.responses_model_client.ResponsesModelClient

```
class openjiuwen.core.foundation.llm.model_clients.responses_model_client.ResponsesModelClient(model_config: ModelRequestConfig, model_client_config: ModelClientConfig)
```

继承 `BaseModelClient`，使用 API Key 调用 OpenAI Responses API（`POST {api_base}/responses`）。当 `client_provider="OpenAI"`（或映射到它的 provider 名称）且 `api_mode="responses"` 时，`Model` 与 `create_model_client` 使用该客户端；Chat Completions 仍由 `OpenAIModelClient` 处理，Anthropic 与 IntelliRouter 客户端会忽略 `api_mode="responses"` 并记录一条警告。直接构造时，它要求 `api_mode="responses"`：配置未设置 `api_mode` 时，客户端使用设置了该值的配置副本；其他取值会报错。它的 HTTP 客户端缓存即 `OpenAIModelClient` 在 Responses 模式下使用的缓存，因此 `OpenAIModelClient` 的 `aclose` / `aclose_connections` 也会关闭它。在 DashScope 别名下，它同样提供 `generate_image`、`generate_speech` 与 `generate_video`。KV Cache 亲和仅支持 Chat Completions：该客户端总是报告不支持亲和，配置 `extensions.kv_cache.mode="affinity"` 时还会记录一条警告。`api_mode="responses"` 的 `OpenAIModelClient`（直接构造，或作为子类经客户端注册表找到）已弃用：它只记录一次警告，并将调用交给 `ResponsesModelClient`。子类的重写对这些调用不生效：Responses 模式的重写请放在 `ResponsesModelClient` 的子类中。

流在 `response.completed` 之前中断（被截断、连接断开或数据损坏）时，调用以 `MODEL_CALL_FAILED` 错误失败，其原因为 `ResponsesStreamInterruptedError`（位于 `openjiuwen.core.foundation.llm.utils`，含 `reason` 与 `partial`）；`OpenAIAccountModelClient` 同样如此。

使用 `Model.stream(..., stream_events=True)` 时，块还会携带类型化更新，见 `ModelStreamEvent`。`OpenAIAccountModelClient` 同样如此。

每次回复都会在 `metadata["responses_items"]` 中保存模型返回的输出项：`invoke` 返回的消息带有该键；`stream` 则在结束事件（`response.completed` 或 `response.incomplete`）对应的块上带有该键。该值包含 `version`、`origin`（provider 键、API 主机与请求的模型）、`reasoning_tokens` 与 `items`。推理项（包括加密内容）及其他类型的输出项完整保存；消息项只保留 `role`、`status` 与 `phase`，函数调用项只保留 `call_id`、`name` 与 `status`，因为文本与参数已在消息中。Chat Completions 请求从不携带该值，模型日志不记录它，轨迹与调测信息只显示输出项的数量与类型。`OpenAIAccountModelClient` 同样如此。

之后的每次请求都会把每条较早回复的推理发回，放在它所引出的工具调用之前（或该回复的文本之前）；`OpenAIAccountModelClient` 同样如此。密封副本（`encrypted_content`）只发给生成它的 provider、API 主机与模型，因此 OpenAI、ChatGPT 登录与 OpenRouter 在此情况下收到完整的推理项。切换到其他模型后，它们收到可读摘要，以一条以 `[Earlier reasoning]` 开头的简短 assistant 消息发送。DeepSeek、GLM、Kimi 与 vLLM 总是以推理项的形式收到可读文本；Qwen（DashScope）与 SGLang 收到它们自己的密封副本，否则收到可读文本。其他服务端不会收到新内容。若消息已不再包含某段推理对应的工具调用或文本，该推理不发送。在 OpenAI、ChatGPT 登录与 OpenRouter 上，推理请求（effort 不为 `"none"`）还会请求 `reasoning.summary: "auto"` 与 `include: ["reasoning.encrypted_content"]`；在 `api.openai.com` 上，对 GPT-5.6 系列与 GPT-6.1 Sol 还会发送 `reasoning.context: "all_turns"`；调用方自行设置的值优先。provider 拒绝摘要时，请求会去掉它重新发送一次，此后客户端对该模型不再发送它。token 计数会计入发回的推理。设置 `extensions.responses.reasoning_replay: "off"` 可关闭以上全部行为。

为 Chat Completions 编写的设置会在请求发出前处理；`OpenAIAccountModelClient` 同样如此。旧的思考开关（`thinking`、`enable_thinking`、`chat_template_kwargs.enable_thinking` 与 `reasoning_effort`）转换为 `reasoning` 设置：直接传入的 `reasoning` 字典优先于这些开关，这些开关又优先于 `ReasoningConfig`。关闭思考时发送 `reasoning: {"effort": "none"}`；对已知总是思考的模型则不发送 `reasoning`。未设置 `max_tokens` 时，`max_completion_tokens` 作为输出上限。`seed`、`n`、`logit_bias`、`presence_penalty`、`frequency_penalty`、`prediction`、`logprobs`、`top_logprobs`、`return_token_ids` 与 `chat_template_kwargs` 按原样发送：provider 拒绝其中某个字段或拒绝 `effort: "none"` 时，请求会去掉该字段重新发送一次，此后客户端对该模型不再发送它。`thinking_budget`、`thinking_strategy` 与 `thinking.budget_tokens` 从不发送（每个客户端记录一次警告），KV Cache 亲和字段同样不发送。

类型不是 `function` 的工具（`web_search`、`mcp`、`namespace` 等）按原样发出，函数工具保留 `defer_loading` 等额外键。哪些工具类型可用取决于 provider：DeepSeek、Qwen、vLLM 与 SGLang 等会忽略不支持的工具类型，且不报错。

任务中途新增的工具：在 OpenAI 自己的 API 主机、ChatGPT 登录（`OpenAIAccountModelClient`）与 Kimi（Moonshot）上，
会话上一次请求中没有的工具会以输入末尾的 `additional_tools` 输入项声明，顶层 `tools` 列表与此前发送的内容保持不变，服务方因此可以复用提示缓存。为此，
每次回复还会在 `responses_items` 中保存 `tool_layout`，简要记录其请求如何发送工具，下一次请求据此构建。若有工具被移除或定义变化、上一次回复来自其他 provider、主机或模型，或历史中丢失了记录，
则重新在顶层发送完整列表，并输出一条 info 日志。其他 provider（DeepSeek 会静默丢弃未知输入项，以及 GLM、Qwen、OpenRouter、vLLM、SGLang 与其他服务）始终在顶层收到完整列表。
将 `extensions.responses.announce_tools` 设为 `"off"` 可让该模型始终在顶层发送完整列表，默认值为 `"auto"`。若模型拒绝该输入项，请求会再发送一次，相应工具放在顶层列表末尾，
客户端此后对该模型的请求也这样发送。

工具结果中的图片（见工具 API 文档“工具结果中的图片”）在 OpenAI、ChatGPT 登录、OpenRouter、DeepSeek、Kimi、Qwen 与 MiniMax 上放入对应调用的 `function_call_output`，形如 `[input_text, input_image]` 列表；其他服务（GLM、vLLM、SGLang 及其他服务器）仍放在工具结果之后的用户消息中。`extensions.responses.tool_image_placement` 可按模型覆盖这一选择。发送前，工具图片按服务商文档中的限制调整：缩小、转为 PNG，数据损坏或无法调整时替换为一条简短说明。若服务商拒绝列表形式，请求会改为把图片放在用户消息中重发一次，此后该客户端对该模型都这样发送。保存的历史不变。`OpenAIAccountModelClient` 同样如此。

PDF、音频与视频（见工具 API 文档“工具结果中的文件、音频与视频”）在服务商文档支持的地方以原生形式发送，任何内容都不会被静默丢弃。工具返回的 PDF 在 OpenAI、ChatGPT 登录与 OpenRouter 上以 `input_file` 放入对应调用的 `function_call_output`；其他服务改为发送从 PDF 提取的文本，其他文件则替换为一条说明。工具返回的音频与视频始终替换为一条说明，告知模型无法接收，因为没有服务商在工具结果中接收它们。用户消息中的文件部分（`input_file` 或 Chat 的 `file`）在 OpenAI、ChatGPT 登录、OpenRouter 与 GLM 上发送，其他服务改为 PDF 的文本或一条说明；音频（`input_audio`，WAV 或 MP3）与视频（`video_url` 或 `input_video`）在 OpenRouter 与 Qwen 的 omni 模型上发送，其他服务替换为一条说明。Kimi 只接收 base64 图片，以链接给出的图片替换为一条说明。Chat 模式下用户消息原样发送，工具返回的文件与音频同样以文本或说明交给模型，不再以 base64 文本出现。

**参数**：

* **model_config**(ModelRequestConfig)：模型请求参数。
* **model_client_config**(ModelClientConfig)：客户端配置。

---

## SiliconFlowModelClient（已删除）

请使用 `Model` + `client_provider="SiliconFlow"`。实现为 `OpenAIModelClient` 别名映射。

---

## class openjiuwen.core.foundation.llm.model_clients.openai_account_model_client.OpenAIAccountModelClient

```
class openjiuwen.core.foundation.llm.model_clients.openai_account_model_client.OpenAIAccountModelClient(model_config: ModelRequestConfig, model_client_config: ModelClientConfig)
```

继承 `ResponsesModelClient`，对接 OpenAI 账户后端（`chatgpt.com/backend-api/codex`）。该 provider 不要求在 `ModelClientConfig` 中配置 `api_key`，而是在请求时通过 `OpenAIAccountAuthManager` 从本地 OAuth 凭据存储中解析访问令牌，并在令牌过期时自动刷新；实现 `invoke`、`stream`，支持 tool_calls、output_parser。

该客户端维护进程级 httpx 长连接客户端缓存，每个基础地址、`verify_ssl`、`ssl_cert`、令牌存储（`auth_path`）和事件循环各一个，因此位于不同令牌存储中的账户不会共用客户端及其 Cookie。`connection_key`、`aclose`、`aclose_connections` 与 `use_shared_llm_http_client` 的用法与 `OpenAIModelClient` 相同。

**参数**：

* **model_config**(ModelRequestConfig)：模型请求参数。
* **model_client_config**(ModelClientConfig)：客户端配置，`client_provider` 需为 `"OpenAIAccount"`，`api_key` 可省略。

---

## DashScopeModelClient（已删除）

请使用 `Model` + `client_provider="DashScope"`。多模态接口由 `OpenAIModelClient`（`api_mode="responses"` 时由 `ResponsesModelClient`）在 DashScope 别名下提供。

---
## class openjiuwen.core.foundation.llm.schema.config.ProviderType

定义了支持的模型服务商类型。

* **OpenAI**：表示 OpenAI 服务商。
* **OpenAIAccount**：表示使用 OpenAI 账户 OAuth 凭据接入的服务商，无需 `api_key`。
* **SiliconFlow**：表示 SiliconFlow 服务商。

---

## class openjiuwen.core.foundation.llm.schema.config.ModelClientConfig

客户端配置数据类。

* **client_id**(str)：客户端唯一标识，用于在 Runner 中注册。默认值：由 `uuid.uuid4()` 自动生成。
* **client_provider**(Union[ProviderType, str])：服务商标识。枚举值：`OpenAI`、`OpenAIAccount`、`SiliconFlow`。
* **api_key**(str)：API 密钥。当 `client_provider` 为 `OpenAIAccount` 时可省略（默认值：`""`），其余内置 provider 均为必填。
* **api_base**(str)：API 基础 URL。对所有内置 provider（含 `OpenAIAccount`）均为必填，不会自动填充默认值。
* **timeout**(float)：请求超时，单位：秒。取值范围大于 0。默认值：`60.0`。
* **max_retries**(int)：最大重试次数。默认值：`3`。
* **verify_ssl**(bool)：是否验证 SSL 证书。默认值：`True`。
* **ssl_cert**(str，可选)：SSL 证书路径。当 `verify_ssl` 为 `True` 时必填。默认值：`None`。
* **extensions**(LLMExtensionsConfig)：按功能分组的设置，例如 `kv_cache`。未知键会被忽略，但 `extensions.responses`（Responses 模式下按模型设置的开关）会拒绝未知键。其开关 `tool_image_placement` 决定工具图片的位置：`"auto"`（默认，按服务商支持情况）、`"inside"`（放入工具的 `function_call_output`）或 `"separate"`（放在工具结果之后的用户消息中）。

---

## class openjiuwen.core.foundation.llm.schema.config.ModelRequestConfig

单次请求的模型参数配置数据类。

* **model_name**(str)：模型名称（别名 `model`）。默认值：`""`。
* **temperature**(float)：温度参数，控制输出的随机性。取值范围为[0, 1]。默认值：`0.95`。
* **top_p**(float)：top_p 采样参数。取值范围为[0, 1]。默认值：`0.95`。
* **max_tokens**(int，可选)：最大生成 token 数。默认值：`None`。
* **stop**(str，可选)：停止序列。默认值：`None`。

---

## class openjiuwen.core.foundation.llm.schema.message.BaseMessage

消息基类。

* **role**(str)：消息角色。
* **content**(Union[str, List[Union[str, dict]]])：消息内容。默认值：`""`。
* **name**(str，可选)：消息发送者名称。默认值：`None`。

---

## class openjiuwen.core.foundation.llm.schema.message.UserMessage

用户消息，继承自 `BaseMessage`。

* **role**(str)：固定为 `"user"`。

---

## class openjiuwen.core.foundation.llm.schema.message.SystemMessage

系统消息，继承自 `BaseMessage`。

* **role**(str)：固定为 `"system"`。

---

## class openjiuwen.core.foundation.llm.schema.message.AssistantMessage

助手消息，继承自 `BaseMessage`。

* **role**(str)：固定为 `"assistant"`。
* **tool_calls**(List[ToolCall]，可选)：工具调用列表。默认值：`None`。
* **usage_metadata**(UsageMetadata，可选)：用量元数据。默认值：`None`。
* **finish_reason**(str)：完成原因，可为 `"stop"` 或 `"tool_calls"`。默认值：`"null"`。
* **parser_content**(Any，可选)：经解析器处理后的内容。默认值：`None`。
* **reasoning_content**(str，可选)：推理内容（部分模型支持）。默认值：`None`。

---

## class openjiuwen.core.foundation.llm.schema.message.ToolMessage

工具消息，继承自 `BaseMessage`。

* **role**(str)：固定为 `"tool"`。
* **tool_call_id**(str)：对应的工具调用 ID。

---

## class openjiuwen.core.foundation.llm.schema.message.UsageMetadata

元数据。

* **code**(int)：响应状态码。默认值：`0`。
* **err_msg**(str)：错误消息。默认值：`""`。
* **prompt**(str)：提示词。默认值：`""`。
* **task_id**(str)：任务 ID。默认值：`""`。
* **model_name**(str)：模型名称。默认值：`""`。
* **total_latency**(float)：总延迟时间。默认值：`0.0`。
* **first_token_time**(str)：首 token 时间。默认值：`""`。
* **request_start_time**(str)：请求开始时间。默认值：`""`。
* **input_tokens**(int)：输入 token 数。默认值：`0`。
* **output_tokens**(int)：输出 token 数。默认值：`0`。
* **total_tokens**(int)：总 token 数。默认值：`0`。
* **cache_tokens**(int)：缓存 token 数。默认值：`0`。

---

## class openjiuwen.core.foundation.llm.schema.message_chunk.BaseMessageChunk

消息块基类，继承自 `BaseMessage`，支持合并内容操作（字符串或列表拼接）。

---

## class openjiuwen.core.foundation.llm.schema.message_chunk.AssistantMessageChunk

助手消息的流式块，继承自 `AssistantMessage` 和 `BaseMessageChunk`。支持与另一 `AssistantMessageChunk` 合并（content、tool_calls 按 id 合并片段（Responses 片段按 item id），usage_metadata、finish_reason 等取后者或合并）。

`stream_events`（tuple[ModelStreamEvent, ...]）保存调用方通过 `Model.stream(stream_events=True)` 请求的类型化更新。它不出现在 `model_dump()` 与 `repr` 中，两个块相加时会被丢弃。`carries_only_stream_events()` 在块只含更新、不含其他内容时返回 `True`。

---

## class openjiuwen.core.foundation.llm.schema.stream_event.ModelStreamEvent

类型化的流式更新（不可变；`provider_event` 更新不可哈希，因为其 `data` 是 dict）。`Model.stream(..., stream_events=True)` 将其放入 `AssistantMessageChunk.stream_events`，仅 OpenAI Responses API 模式支持。provider 事件的更新附在该事件对应的块上；不产生文本、推理或工具调用的事件对应一个只含更新的块。这类块不会开始或延长流式超时计时，轨迹也会跳过它们。每个块的其他字段与不开启该选项时相同。

更新携带 provider 原样返回的输出。`LLM_STREAM_OUTPUT` 变换收到的每个块都带有其更新：修改块文本的变换必须同时修改或丢弃对应的增量；基于 `model_dump()` 构建新块的变换必须把 `stream_events` 复制过去，因为导出结果不包含该字段。

* **kind**(ModelStreamEventKind)：发生了什么，见下文。
* **response_id**、**model**(str，可选)：响应的 id 与模型。
* **item_id**、**item_type**、**output_index**(可选)：条目更新所属的输出项。函数调用还带有 **call_id**、**name** 与 **tool_call_index**（即其块中 `ToolCall.index` 的值）。
* **delta**(str)：增量添加的文本；**refusal**(bool) 标记拒答文本。
* **part**(`text` 或 `summary`)、**part_index**(int，可选)：推理增量来自哪一部分。
* **status**、**reason**、**message**(str，可选)：输出项或响应的状态、未完成或失败的原因，以及错误消息。
* **open_item_ids**(tuple[str, ...])：流失败时已开始但尚未结束的输出项。
* **event_type**、**data**：用于 `provider_event`，即事件类型及收到的原始事件。

`ModelStreamEventKind` 的取值按出现顺序为：`response_started` 一次；每个输出项依次为 `item_started`、其 `reasoning_delta`、`text_delta` 或 `arguments_delta` 更新，以及 `item_done`；最后是以下之一：`response_done`（位于 `response.completed` 或 `response.incomplete` 对应的块上）、`response_failed`（`response.failed`、`error` 或 `response.cancelled`）或 `stream_interrupted`（带有 `ResponsesStreamInterruptedError` 的 `reason`）。失败的更新单独位于一个块上：先上报错误（`LLM_CALL_ERROR` 回调与错误日志），再发出该更新，然后抛出错误；在该更新处停止读取的调用方不会收到异常。`Model.stream` 超时或调用方提前停止读取时，流结束时没有结束更新。仅在输出项结束时、或仅在 `response.completed` 或 `response.incomplete` 的输出列表中才到达的文本、推理与参数，会在 `item_done` 之前作为一个增量发出，因此拼接各增量即得到合并后的块所含内容；推理增量保留各部分之间的换行符。`item_done` 不携带内容：完整的输出项位于结束块的 `metadata["responses_items"]` 中。`provider_event` 携带解析器不读取的事件，例如 `response.metadata` 与托管工具事件；`content_part.*`、`reasoning_summary_part.*` 以及文本、推理与参数的 `.done` 事件不产生更新。

---

## class openjiuwen.core.foundation.llm.schema.tool_call.ToolCall

单次工具调用数据类。

* **id**(str，可选)：工具调用 ID。
* **type**(str)：工具调用类型。
* **name**(str)：工具名称。
* **arguments**(str)：工具参数（JSON 字符串）。
* **index**(int，可选)：工具调用索引，用于区分多次工具调用。默认值：`None`。
* **response_item_id**(str，可选)：部分协议中用于区分响应条目 ID 与工具调用 ID 的厂商响应条目 ID。默认值：`None`。

---

## class openjiuwen.core.foundation.llm.schema.generation_response.GenerationResponse

```
class openjiuwen.core.foundation.llm.schema.generation_response.GenerationResponse()
```

生成响应基类，所有生成类响应（图像、语音、视频）的父类。

**字段**：

* **model**(str，可选)：使用的模型名称。默认值：`None`。

---

## class openjiuwen.core.foundation.llm.schema.generation_response.ImageGenerationResponse

```
class openjiuwen.core.foundation.llm.schema.generation_response.ImageGenerationResponse()
```

图像生成响应类，继承自`GenerationResponse`。用于返回图像生成API的结果。

**字段**：

* **images**(List[str])：生成的图片URL列表。默认值：`None`。
* **images_base64**(List[str])：Base64编码的图片列表。默认值：`None`。
* **created**(int，可选)：创建时间戳。默认值：`None`。

**配置**：

* **model_config**：`ConfigDict(arbitrary_types_allowed=True)`，允许使用任意类型（如bytes等非标准类型）。

**样例**：

```python
>>> from openjiuwen.core.foundation.llm.schema.generation_response import ImageGenerationResponse
>>>
>>> response = ImageGenerationResponse(
>>>     model="qwen-image-max",
>>>     images=["https://example.com/image1.jpg"],
>>>     created=1704038400
>>> )
>>> print(response.model)
qwen-image-max
>>> print(response.images[0])
https://example.com/image1.jpg
```

---

## class openjiuwen.core.foundation.llm.schema.generation_response.AudioGenerationResponse

```
class openjiuwen.core.foundation.llm.schema.generation_response.AudioGenerationResponse()
```

音频/语音生成响应类，继承自`GenerationResponse`。用于返回语音合成API的结果。

**字段**：

* **audio_url**(str，可选)：生成的音频URL。默认值：`None`。
* **audio_data**(bytes，可选)：音频二进制数据。默认值：`None`。
* **duration**(float，可选)：音频时长（秒）。默认值：`None`。
* **format**(str，可选)：音频格式（如`"mp3"`、`"wav"`等）。默认值：`"mp3"`。

**配置**：

* **model_config**：`ConfigDict(arbitrary_types_allowed=True)`，允许使用任意类型（如bytes等非标准类型）。

**样例**：

```python
>>> from openjiuwen.core.foundation.llm.schema.generation_response import AudioGenerationResponse
>>>
>>> response = AudioGenerationResponse(
>>>     model="qwen3-tts-flash",
>>>     audio_url="https://example.com/audio1.mp3",
>>>     duration=3.5,
>>>     format="mp3"
>>> )
>>> print(response.duration)
3.5
>>> print(response.format)
mp3
```

---

## class openjiuwen.core.foundation.llm.schema.generation_response.VideoGenerationResponse

```
class openjiuwen.core.foundation.llm.schema.generation_response.VideoGenerationResponse()
```

视频生成响应类，继承自`GenerationResponse`。用于返回视频生成API的结果。

**字段**：

* **video_url**(str，可选)：生成的视频URL。默认值：`None`。
* **video_data**(bytes，可选)：视频二进制数据。默认值：`None`。
* **duration**(float，可选)：视频时长（秒）。默认值：`None`。
* **resolution**(str，可选)：视频分辨率（如`"1920x1080"`）。默认值：`None`。
* **format**(str，可选)：视频格式（如`"mp4"`、`"avi"`等）。默认值：`"mp4"`。

**配置**：

* **model_config**：`ConfigDict(arbitrary_types_allowed=True)`，允许使用任意类型（如bytes等非标准类型）。

**样例**：

```python
>>> from openjiuwen.core.foundation.llm.schema.generation_response import VideoGenerationResponse
>>>
>>> response = VideoGenerationResponse(
>>>     model="wan2.6-t2v",
>>>     video_url="https://example.com/video1.mp4",
>>>     duration=5.0,
>>>     resolution="1280*720",
>>>     format="mp4"
>>> )
>>> print(response.duration)
5.0
>>> print(response.resolution)
1280*720
```

---

## class openjiuwen.core.foundation.llm.model_clients.anthropic_model_client.AnthropicModelClient

```
class openjiuwen.core.foundation.llm.model_clients.anthropic_model_client.AnthropicModelClient(model_config: ModelRequestConfig, model_client_config: ModelClientConfig)
```

继承 `BaseModelClient`，对接 Anthropic Messages API（Claude 系列模型）。实现 `invoke`、`stream`，支持 tool_calls、output_parser 与提示词缓存（`cache_control`）。

该客户端维护进程级 `AsyncAnthropic` 客户端缓存池，按 `api_key`、`api_base`、`verify_ssl`、`ssl_cert` 分桶复用 httpx 长连接；可通过 `connection_key` 计算连接标识，通过 `aclose` / `aclose_connections` 关闭连接池。`_normalize_base_url` 会自动剥离 `api_base` 末尾的 `/v1`，避免与 SDK 自动追加的 `/v1/messages` 重复拼接。

**参数**：

* **model_config**(ModelRequestConfig)：模型请求参数。
* **model_client_config**(ModelClientConfig)：客户端配置，`client_provider` 需为 `"Anthropic"`。

---

## 已删除的厂商客户端

`DeepSeekModelClient`、`AscendAffinityModelClient`、`InferenceAffinityModelClient`、`OpenRouterModelClient` 已删除。请使用 `Model` + 对应 `client_provider` 字符串。

---
## class openjiuwen.core.foundation.llm.model_clients.intelli_router_model_client.IntelliRouterModelClient

```
class openjiuwen.core.foundation.llm.model_clients.intelli_router_model_client.IntelliRouterModelClient(model_config: ModelRequestConfig, model_client_config: ModelClientConfig, router: Optional[ReliableRouter] = None)
```

继承 `BaseModelClient`，封装 `intelli_router.ReliableRouter`，提供 API 池化、智能路由、自动重试、流式输出与多模态生成（图像/语音/视频）。实现 `invoke`、`stream`；`generate_image` / `generate_speech` / `generate_video` 会解析 provider 并委托 DashScope 执行。

**参数**：

* **model_config**(ModelRequestConfig)：模型请求参数。
* **model_client_config**(ModelClientConfig)：客户端配置，`client_provider` 需为 `"intelli_router"`。路由相关参数从 `__pydantic_extra__` 提取（见下 `IntelliRouterClientConfig`）。
* **router**(ReliableRouter，可选)：外部传入已构造的 `ReliableRouter` 实例；未传时按配置自动从模块级缓存获取或创建。

> **依赖**：需安装 `intelli-router` 包，否则构造时抛出 `ModelError`（`MODEL_SERVICE_CONFIG_ERROR`）。

---

## class openjiuwen.core.foundation.llm.model_clients.intelli_router_model_client.IntelliRouterClientConfig

```
class IntelliRouterClientConfig(deployments: list[dict] = [], strategy: str = "simple-shuffle", num_retries: int = 3, timeout: float = 30.0, strategy_kwargs: dict = {}, enable_health_check: bool = False, health_check_interval: float = 300.0, verify_ssl: bool = True, enable_observability: bool = False, web_dashboard_port: int = 0)
```

从 `ModelClientConfig` 抽取的 IntelliRouter 类型化配置（`@dataclass`）。通过 `from_model_client_config(config)` 类方法从 `ModelClientConfig.__pydantic_extra__` 读取以下字段：

* `intelli_router_deployments`：部署列表，每个部署含 `id`、`model_name`、`api_key`、`api_base`、`provider`、`tpm`、`rpm` 等。
* `intelli_router_strategy`(默认 `"simple-shuffle"`)、`intelli_router_strategy_kwargs`：路由策略及其参数。
* `intelli_router_num_retries`(默认 `3`)、`intelli_router_timeout`(默认 `30.0`)：重试次数与超时。
* `intelli_router_enable_health_check`(默认 `False`)、`intelli_router_health_check_interval`(默认 `300.0`)：健康检查开关与间隔。
* `intelli_router_enable_observability`(默认 `False`)、`intelli_router_web_dashboard_port`(默认 `0`)：可观测性与 Web 仪表盘端口。

---

## class openjiuwen.core.foundation.llm.output_parsers.output_parser.BaseOutputParser

输出解析器抽象基类。开发者可基于此类实现自定义输出解析器。

### abstractmethod async parse(inputs) -> Any

异步解析 LLM 输出。

**参数**：

* **inputs**：AssistantMessage 或其 content 字符串。

**返回**：

解析后的结果。

### abstractmethod async stream_parse(streaming_inputs: AsyncIterator) -> AsyncIterator[Any]

异步流式解析 LLM 输出。

**参数**：

* **streaming_inputs**(AsyncIterator)：AsyncIterator[AssistantMessageChunk] 流式输入。

**返回**：

**AsyncIterator[Any]**，解析结果片段的异步迭代器。

---

## class openjiuwen.core.foundation.llm.output_parsers.json_output_parser.JsonOutputParser

JSON 输出解析器，继承自 `BaseOutputParser`。从 AssistantMessage 或字符串中提取 `` ```json ... ``` `` 代码块并解析为 JSON 对象；支持流式解析。

### async parse(llm_output: Union[str, AssistantMessage]) -> Any

解析 LLM 输出中的 JSON 内容。

**参数**：

* **llm_output**(Union[str, AssistantMessage])：LLM 输出，可为字符串或 AssistantMessage。

**返回**：

解析后的 JSON 对象，解析失败返回 `None`。

### async stream_parse(streaming_inputs: AsyncIterator[Union[str, AssistantMessageChunk]]) -> AsyncIterator[Optional[Dict[str, Any]]]

流式解析 JSON 内容。

**参数**：

* **streaming_inputs**(AsyncIterator)：流式输入。

**返回**：

**AsyncIterator[Optional[Dict[str, Any]]]**，解析结果的异步迭代器。

---

> **说明**：`model_client_config` 不可为 `None`；`client_provider` 当前支持 `"OpenAI"`、`"OpenAIAccount"`、`"SiliconFlow"`、`"DashScope"`、`"Anthropic"`、`"DeepSeek"`、`"AscendAffinity"`、`"OpenRouter"`、`"intelli_router"`，其他值会抛出异常并提示支持的类型。未传的 `temperature`、`top_p`、`max_tokens`、`stop` 等将使用 `model_config` 中的默认值。
